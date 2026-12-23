"""Assemble the public Pages artifact from validated elemental surface files."""
from build_pes import assemble
import hashlib
import json
import math
import re
import shutil
import sys
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(path, data):
    record = data['record']
    key = record['id']
    symbol, = record['materials']
    phase = data['material_id']
    require(re.fullmatch(r'[A-Z][a-z]?', symbol) and re.fullmatch(r'mp-\d+', phase)
            and path.stem == f'{symbol}_{phase}', 'invalid element or phase filename')
    require(re.fullmatch(r'[a-z0-9-]+', key) and record['kind'] == 'surface'
            and record.get('material_id', phase) == phase, 'invalid surface identity')
    for field in ('title','property','property_label','quality','quality_label','comparison_group','unit'):
        require(isinstance(record[field], str) and record[field], field)
    require(isinstance(record['conditions'], dict) and record['provenance']['model']
            and isinstance(record['provenance']['modal'], str), 'missing calculation provenance')
    facets = set()
    for row in record['surfaces']:
        facet = row['facet']
        require(isinstance(facet, str) and facet not in facets and math.isfinite(row['gamma_J_m2'])
                and row['gamma_J_m2'] >= 0, 'invalid facet or surface energy')
        facets.add(facet)
        geom = row['geometry']
        require(len(geom['symbols']) == len(geom['positions']) == row['atoms'] > 0
                and set(geom['symbols']) == {symbol} and len(geom['cell']) == 3
                and all(len(v) == 3 and all(map(math.isfinite, v)) for v in geom['cell'] + geom['positions'])
                and re.fullmatch(r'[a-f0-9]{64}', row['structure_sha256']), 'invalid slab geometry or provenance')
    require(facets, 'missing facet results')
    for mesh in [record['shape'], *record.get('wulff_comparison', {}).values()]:
        require(mesh['vertices'] and mesh['faces'] and mesh['area_fractions'], 'empty Wulff mesh')
        for face in mesh['faces']:
            require(len(face['indices']) >= 3 and all(isinstance(i,int) and 0 <= i < len(mesh['vertices'])
                    for i in face['indices']), 'invalid Wulff face')


def copper_g_faces(out, checkpoint):
    folder = ROOT / '05_cug_faces'
    data = json.loads((folder/'results.json').read_text())
    require(data['checkpoint_sha256'] == checkpoint, 'inconsistent G-phase model')
    seen = set()
    for row in [*data['interfaces'], *data['slabs'].values()]:
        path = folder / row['file']
        require(path.parent == folder and path.suffix == '.extxyz' and
                hashlib.sha256(path.read_bytes()).hexdigest() == row['sha256'], 'Cu/G structure mismatch')
        count = int(path.read_text().splitlines()[0])
        cu = row['n_Cu']
        require(count == row['atoms'] and 0 <= cu < count and (count-cu)%29 == 0, 'Cu/G atom count')
        excess = row['energy_eV'] - cu*data['Cu_ref_eV_atom'] - (count-cu)*row['G_ref_eV_atom']
        gamma = excess*16.02176634/(2*row['area_A2'])
        require(abs(gamma-row['gamma_J_m2']) < 1e-7 and row['fmax_eV_A'] < .00345, 'Cu/G energy or force')
        key = f"G{row['G']}_T{row['termination']}"
        require(row['cut'] == data['slabs'][key]['cut'], 'mismatched G termination')
        if cu:
            require(row['traction_eV_A3'] < .00045, 'Cu/G residual traction')
            seen.add((row['Cu'], row['G']))
    require(seen == {(a,b) for a in data['faces'] for b in data['faces']}, 'missing Cu/G pair')
    require(len(data['interfaces']) == 87, 'missing G terminations')
    study = json.loads((folder/'study.json').read_text())
    require({r['name'] for r in study['boundary']} == {'dry','G','delta'}, 'missing grain boundary')
    require({r['name'] for r in study['shapes']} ==
            {f'{p}_{s}' for p in ('G','delta') for s in ('film','lens','sphere','plate')}, 'missing morphology')
    for row in [*data['delta'], *study['boundary'], *study['shapes']]:
        path = folder / row['file']
        require(path.parent == folder and path.suffix == '.extxyz' and
                hashlib.sha256(path.read_bytes()).hexdigest() == row['sha256'], 'structure mismatch')
        lines = path.read_text().splitlines()
        require(int(lines[0]) == row['atoms'] == len(lines)-2, 'structure atom count')
    seen = set()
    for r in data['delta']:
        cu = r['n_Cu']
        excess = r['energy_eV'] - cu*data['Cu_ref_eV_atom'] - (r['atoms']-cu)*r['ref_eV_atom']
        require(abs(excess*16.02176634/(2*r['area_A2'])-r['gamma_J_m2']) < 1e-7 and
                r['fmax_eV_A'] < .00345 and r['traction_eV_A3'] < .00045, 'Cu/delta convergence or energy')
        seen.add((r['Cu'],r['Ni2Si'],r['termination']))
    require(len(data['delta']) == 96 and seen == {(a,b,t) for a in data['faces']
            for b in ('100','010','001','110','101','011','111','210') for t in (1,2)}, 'missing Cu/delta cut')
    shutil.copytree(folder, out/folder.name, dirs_exist_ok=True)
    return data


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    phases = out / '01_surface'
    phases.mkdir(exist_ok=True)
    db = json.loads((ROOT / 'catalog.json').read_text())
    records = {r['id']: r for r in db['records']}
    # Preserve catalog order while letting the phase uploads own their model data.
    for key, r in records.items():
        if r['kind'] == 'surface' and re.fullmatch(r'[A-Z][a-z]?', r['materials'][0]):
            records[key] = {'id':key}
            db['model_comparison']['surfaces'].pop(key, None)
    stubs = {}
    phase_ids = set()
    for path in sorted((ROOT / '01_surface').glob('*.json')):
        try:
            data = json.loads(path.read_text())
            validate(path, data)
            raw = json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
            require(not any(x in raw for x in (b'"/home/',b'"/data3/',b'checkpoint_path',b'slurm_job_id')), 'private metadata')
            r = data['record']
            key, phase = r['id'], data['material_id']
            require(key not in stubs and phase not in phase_ids and not records.get(key, {}).get('kind'), 'duplicate record or phase')
            phase_ids.add(phase)
            name = f'{path.stem}.{hashlib.sha256(raw).hexdigest()[:16]}.json'
            (phases / name).write_bytes(raw)
            records[key] = r
            stub = {k:r[k] for k in ('id','kind','materials','title','quality','quality_label','property','property_label','comparison_group','unit','value')}
            stub['surfaces'] = [{k:f[k] for k in ('facet','gamma_J_m2')} for f in r['surfaces']]
            if 'paired_face' in r:
                stub['paired_face'] = r['paired_face']
            stubs[key] = dict(stub, material_id=phase, surface_file='01_surface/' + name)
            if 'nano' in data:
                db['model_comparison']['surfaces'][key] = data['nano']
            db['surface_model_failures'].pop(phase, None)
            if 'failures' in data:
                db['surface_model_failures'][phase] = data['failures']
        except (TypeError, KeyError, ValueError) as err:
            raise ValueError(f'{path.name}: {err}') from err
    require(all('kind' in r for r in records.values()), 'missing phase file for a registered record')
    pes_files, layers_by_id = assemble(ROOT, out, records)
    db['interface_pes'] = {key:dict(file=file,model='SevenNet-Omni(MPA)',method='rigid',
        twist_offset_deg=0,tilt_offset_deg=0,unit='J/m²',source_sha256=records[key]['provenance']['structure_sha256'],
        checkpoint_sha256=records[key]['provenance']['checkpoint_sha256'],
        layers=[dict(gap_A=l['gap'],dz_A=l['dz'],grid_size=len(l['gamma'])) for l in layers_by_id[key]])
        for key,file in pes_files.items()}
    bundle_dir = ROOT/'04_surface_reproduction'
    bundles = json.loads((bundle_dir/'index.json').read_text())
    db['surface_reproduction'] = {}
    for key, stub in stubs.items():
        phase = stub['material_id']
        record = records[key]
        for model, bundle in bundles.get(phase, {}).items():
            path = bundle_dir/f'{phase}-{model}.zip'
            require(str(path.relative_to(ROOT)) == bundle['file'], 'invalid surface archive path')
            with ZipFile(path) as archive:
                meta = json.loads(archive.read('conditions.json'))
            require(meta['material_id']==phase and meta['model']==model and set(bundle['facets'])==set(meta['facets']), 'invalid surface archive identity')
            info = {'omni':record['provenance'],'mace':record.get('mace_comparison'),'nano':record.get('nano_relaxed')}[model]
            if not info or meta['checkpoint_sha256'] != info['checkpoint_sha256']:
                continue
            values = ({s['facet']:s['gamma_J_m2'] for s in record['surfaces']} if model=='omni' else
                      db['model_comparison']['surfaces'].get(key,{}) if model=='nano' else
                      {facet:s['gamma_J_m2'] for facet,s in info['facets'].items()})
            if all(facet in values and abs(values[facet]-s['gamma_J_m2'])<1e-8 for facet,s in meta['facets'].items()):
                db['surface_reproduction'].setdefault(phase,{})[model]=bundle
    shutil.copytree(bundle_dir, out/bundle_dir.name, dirs_exist_ok=True)
    periodic_dir = ROOT / '03_periodic_interface'
    periodic = json.loads((periodic_dir / 'references.json').read_text())
    for key, ref in periodic.items():
        parent = records[key]
        materials = parent['materials']
        require(materials in (['Cu','Ni'], ['Al','Zn'], ['Cu','Ni2Si']) and ref['checkpoint_sha256'] == parent['provenance']['checkpoint_sha256'], 'invalid periodic reference')
        variants = ref.get('branches', [ref])
        if 'branches' in ref:
            require('gamma_J_m2' not in ref and len({v['initial_gap_A'] for v in variants}) == len(variants) >= 2, 'invalid periodic branches')
        for v in variants:
            structure = ROOT / v['structure_file']
            require(structure.parent == periodic_dir and structure.suffix == '.extxyz' and hashlib.sha256(structure.read_bytes()).hexdigest() == v['structure_sha256'], 'periodic structure mismatch')
            if materials==['Cu','Ni2Si']:
                excess = v['energy_eV'] - v['n_Cu']*v['bulk_Cu_eV_atom'] - v['n_film_atoms']*v['bulk_film_eV_atom']
            else:
                excess = v['energy_eV'] - sum(v['n_'+el]*v['bulk_'+el+'_eV_atom'] for el in materials)
            require(ref['interfaces'] == 2 and v['gap_A'] > 0 and abs(v['gamma_J_m2'] - excess*16.02176634/(2*ref['area_A2'])) < 1e-7, 'periodic energy mismatch')
    shutil.copytree(periodic_dir, out / periodic_dir.name, dirs_exist_ok=True)
    db['periodic_interfaces'] = periodic
    db['cug_faces'] = copper_g_faces(out, records['gphase-surface-structures']['provenance']['checkpoint_sha256'])
    db['records'] = list(records.values())
    write_json(out / 'catalog.json', db)
    db['records'] = [stubs.get(r['id'], r) for r in db['records']]
    payload = json.dumps(db, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    (out / 'site-data.js').write_text('const SITE_DB=' + payload + ';\n')

    for condition in ('100_0','100_45','111'):
        bundle = ROOT / f'cu-ni-pes-{condition}.zip'
        shutil.copyfile(bundle, out / bundle.name)
    for path in ROOT.glob('*.html'):
        if path.name == 'index.html':
            html = path.read_text()
            if 'const DB=SITE_DB;' not in html:
                html, changes = re.subn(r'^const DB=\{.*\};$', 'const DB=SITE_DB;', html, flags=re.M)
                require(changes == 1, 'missing catalog binding in index.html')
                html = html.replace('</main><script>', '</main><script src="site-data.js"></script><script>')
            require('src="site-data.js"' in html and 'fetch(record.surface_file)' in html, 'missing phase loader')
            for binding in ('pairMinima','facetGammaMin'):
                pattern = rf'^const {binding}=(.*);$'
                match = re.search(pattern,html,re.M)
                values = json.loads(match[1])
                for key, layers in layers_by_id.items():
                    pair = '/'.join(records[key]['materials'])
                    for i,layer in enumerate(layers):
                        a,b = layer['minimum']
                        gamma = layer['gamma'][b][a]
                        if binding=='facetGammaMin':
                            values[key]=min(values.get(key,gamma),gamma)
                        else:
                            winner=values[pair]
                            target=dict(record=key,gamma=gamma,at='minimum',viewer='pes.html',layer=i)
                            mapped=winner.get('mapped',winner)
                            if gamma < winner['gamma']-1e-6:
                                values[pair]={**target,'mapped':target}
                            elif gamma < mapped['gamma']-1e-6:
                                winner['mapped']=target
                html = re.sub(pattern,lambda m:f'const {binding}='+json.dumps(values,separators=(',',':'))+';',html,flags=re.M)
            (out / path.name).write_text(html)
        elif path.name=='pes.html':
            html=path.read_text().replace('const uploadedPesFiles={};','const uploadedPesFiles='+json.dumps(pes_files)+';')
            (out/path.name).write_text(html)
        else:
            shutil.copyfile(path, out / path.name)
    shutil.copyfile(ROOT / '.nojekyll', out / '.nojekyll')


if __name__ == '__main__':
    build(Path(sys.argv[1]))

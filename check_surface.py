"""Exercise every uploaded phase and its Wulff models before deploying Pages."""
import json
import os
import re
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


site = Path(sys.argv[1])
records = json.loads((site / 'catalog.json').read_text())['records']
with ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=site)) as server, sync_playwright() as pw:
    Thread(target=server.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{server.server_port}/'
    browser = pw.chromium.launch(executable_path=os.getenv('INTERFACE_CHROMIUM'), args=['--no-sandbox'])
    page = browser.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    for width in (390, 1440):
        page.set_viewport_size({'width':width, 'height':900})
        page.goto(url + '#interface')
        for record in records:
            if record['kind'] != 'surface' or len(record['materials'][0]) > 2:
                continue
            page.goto(url + '#' + record['id'])
            expect(page.locator('#title')).to_have_text(record['title'])
            expect(page.locator('#surface-load-status')).to_be_hidden()
            reference = page.locator('[data-series-model="tran"]')
            if reference.count():
                expect(page.locator('[data-series-model]').first).to_have_attribute('data-series-model', 'tran')
                expect(reference).to_have_attribute('aria-pressed', 'true')
            if record['id'] == 'cu-surface-wulff':
                scope = page.locator('#shape-controls select')
                expect(page.locator('#value')).to_contain_text('1.3385')
                expect(page.locator('#value')).to_contain_text('DFT · Tran')
                expect(page.locator('#crystal-data h3').first).to_have_text('Tran DFT 원자료 · 전체 13면족')
                expect(page.locator('#surface-source-action a')).to_have_attribute('href','https://crystalium.materialyze.ai/data/Cu')
                scope.select_option('3')
                shape = page.locator('#crystal-shape')
                original = shape.inner_html()
                shape.press('ArrowRight')
                rotated = shape.inner_html()
                assert rotated != original
                page.locator('[data-series-model="omni"]').click()
                expect(page.locator('#value')).to_contain_text('1.2848')
                expect(page.locator('#surface-source-action a')).to_have_attribute('href','04_surface_reproduction/mp-30-omni.zip')
                reference.click()
                expect(scope).to_have_value('3')
                assert shape.inner_html() == rotated
            for model in record.get('wulff_comparison', {}):
                button = page.locator(f'[data-series-model="{model}"]')
                button.click()
                expect(button).to_have_attribute('aria-pressed', 'true')
                assert page.locator('#crystal-shape polygon').count() > 0
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), record['id']
        phase = next(r for r in records if r['id']=='gphase-surface-structures')
        page.goto(url + '#' + phase['id'])
        expect(page.locator('#title')).to_have_text(phase['title'])
        expect(page.locator('#value')).to_contain_text('양면 평균')
        page.locator('#view-slab').click()
        for facet in phase['surfaces']:
            page.locator('#facet-picker').select_option(facet['facet'])
            expect(page.locator('#slab-description')).to_contain_text('두 면 평균')
            assert page.evaluate('selectedFacet.atoms') == facet['atoms']
        for model in ('omni', 'nano', 'mace'):
            page.goto(url + '#grain-boundary?type=twist&model=' + model)
            expect(page.locator('#gb-map-title')).to_have_text('미끄럼 PES')
            expect(page.locator('#gb-pes-method')).to_have_text('Cu(100) / Cu(100) · Σ5 Twist · 강체 이동')
            gamma = json.loads((site/'catalog.json').read_text())['grain_boundary_models'][model]['twist']['gamma']
            expect(page.locator('#gb-map-value')).to_contain_text(f'{gamma:.3f} J/m²')
            page.locator('#gb-a').press('ArrowRight')
            expect(page.locator('#gb-map-value')).to_contain_text('Δγ')
        page.goto(url+'#grain-boundary?type=twist&model=omni')
        for kind,face in [('tilt','Cu(0−21) / Cu(0−12)'),('twist','Cu(100) / Cu(100)')]:
            button=page.locator(f'#gb-facets [data-gb="{kind}"]')
            button.click()
            expect(button).to_have_attribute('aria-pressed','true')
            expect(page.locator('#gb-plane')).to_have_text(face)
            expect(page.locator('#gb-pes-method')).to_contain_text(face+' · Σ5 '+kind.title()+' · 강체 이동')
            expect(page.locator('#gb-minimum')).to_be_enabled()
            assert page.url.endswith('type='+kind+'&model=omni')
        periodic = json.loads((site/'catalog.json').read_text())['periodic_interfaces']
        for key, ref in periodic.items():
            page.goto(url+'#'+key+'?view=overview')
            chart = page.get_by_role('region', name='무진공 기준 계면에너지')
            if 'branches' in ref:
                expect(chart.locator(f'[data-facet-record="{key}"]')).to_contain_text('초기 간격별 두 해')
                for branch in ref['branches']:
                    expect(chart).to_contain_text(f"{branch['gamma_J_m2']:.4f} J/m²")
                    expect(chart).to_contain_text(f"{branch['gap_A']:.3f} Å")
                    expect(chart.locator(f'a[href="{branch["structure_file"]}"]')).to_have_count(1)
            else:
                expect(chart.locator(f'[data-facet-record="{key}"] strong')).to_contain_text(f"{ref['gamma_J_m2']:.3f}")
                expect(chart).to_contain_text(f"{ref['gap_A']:.3f} Å")
                expect(chart.get_by_role('link')).to_have_attribute('href', ref['structure_file'])
        for record in records:
            if record['kind']!='interface':
                continue
            page.goto(url+'#'+record['id']+'?view=overview')
            expect(page.locator('#condition-choice')).to_have_count(0)
            frame=page.frame_locator('#overview-pes')
            expect(frame.get_by_role('heading',name='미끄럼 PES',exact=True)).to_be_visible()
            expect(frame.locator('#pes-method')).not_to_be_empty()
            expect(page.locator('#pair-resources > dl > dt')).to_have_text(['PES 지도 비교','용질 편석'])
            expect(frame.locator('#minimum')).to_have_text('이 지도의 최저점')
            expect(frame.locator('#atoms')).to_be_visible()
            expect(frame.locator('.energy dt')).to_contain_text(['계면에너지','상대에너지','계면 간격'])
            expect(frame.locator('#normal-method,#fixed-method')).to_have_count(0)
            expect(frame.locator('#ua')).not_to_be_empty()
            if record['id']=='builder-al111-zn001-c4':
                expect(frame.locator('#gap-reading')).to_have_text('2.277')
                frame.locator('#u').press('ArrowRight')
                expect(frame.locator('#gap-reading')).to_have_text('2.225')
        for slug in ('al100-zn100-c1','al210-zn001-c1','cu110-ni110-c1','cu110-ni100-c1'):
            grid=json.loads((site/'03_periodic_interface'/f'{slug}-normal.json').read_text())
            page.goto(url+'#builder-'+slug+'?view=overview')
            frame=page.frame_locator('#overview-pes')
            expect(frame.get_by_role('heading',name='미끄럼 PES',exact=True)).to_be_visible()
            for i in (0,1):
                expect(frame.locator('#value')).to_have_text(f"{grid['gamma_J_m2'][0][i]:.4f}")
                expect(frame.locator('#gap-reading')).to_have_text(f"{grid['gap_A'][0][i]:.3f}")
                if i==0:
                    frame.locator('#u').press('ArrowRight')
            frame.locator('#minimum').click()
            expect(frame.locator('#delta')).to_have_text('0.0000')
        for record,expected in [('builder-cu110-ni2si100-c1','0.9984'),('builder-cu111-ni2si011-c1','0.7116')]:
            page.goto(url+'#'+record+'?view=overview')
            chart=page.get_by_role('region', name='무진공 기준 계면에너지')
            expect(chart.locator('[data-facet-record]')).to_have_count(2)
            frame=page.frame_locator('#overview-pes')
            expect(frame.locator('#value')).to_have_text(expected)
            frame.locator('#u').press('ArrowRight')
            expect(frame.locator('#value')).not_to_have_text(expected)
            frame.locator('#minimum').click()
            expect(frame.locator('#delta')).to_have_text('0.0000')
            page.get_by_text('진공 슬랩 접합일',exact=False).first.click()
            expect(page.locator('details.facet-chart [data-facet-record]')).to_have_count(4)
        page.goto(url+'#builder-cu100-ni2si001-c1?view=overview')
        frame=page.frame_locator('#overview-pes')
        expect(frame.locator('#value')).to_have_text('—')
        expect(frame.locator('#minimum')).to_be_disabled()
        for key in ['cugphase-mpa','builder-cu100-ni2si001-c1']:
            page.goto(url+'#'+key+'?view=overview')
            expect(page.locator('#overview-panel')).to_have_attribute('data-record',key)
            expect(page.locator('#pair-resources')).not_to_have_attribute('open','')
            page.locator('#pair-resources > summary').click()
            expect(page.locator('#screen-table')).to_be_hidden()
            expect(page.locator('#screen-chart button')).to_have_count(6)
            page.locator('#site-solutes [data-solute=Ni]').click()
            page.locator('#screen-chart [data-pin=upper_contact_1]').click()
            expect(page.locator('#seg-pins [data-pin=upper_contact_1]')).to_have_attribute('aria-pressed','true')
            page.locator('#seg-pins [data-pin=interior_1]').press('Enter')
            expect(page.locator('#screen-readout')).to_contain_text('0.0000 eV')
        page.goto(url+'#cugphase-mpa?view=overview')
        page.locator('#study-nav [href="#grain-film"]').click()
        study = page.locator('cu-study')
        expect(study.locator('canvas')).to_have_attribute('data-file','cell72_G_second.extxyz')
        study.locator('[data-item="delta"]').click()
        expect(study.locator('.cs-note')).to_contain_text('+1.4998')
        expect(study.locator('canvas')).to_have_attribute('data-file','cell72_delta_resume.extxyz')
        study.locator('[data-item="dry"]').click()
        expect(study.locator('canvas')).to_have_attribute('data-file','cell72_dry_second.extxyz')
        page.locator('#boundary-nav a').last.click()
        expect(page.locator('#gb-panel')).to_be_visible()
        expect(page.locator('#boundary-nav a').last).to_have_attribute('aria-current','page')
        page.locator('#study-nav [href="#precipitate-morphology"]').click()
        expect(study.locator('canvas')).to_have_attribute('data-file','cell73_G_lens.extxyz')
        study.locator('[data-phase="delta"]').click()
        expect(study.locator('[data-item="lens"]')).to_contain_text('−41.48')
        study.locator('[data-item="plate"]').click()
        expect(study.locator('canvas')).to_have_attribute('data-file','cell73_delta_plate.extxyz')
        study.locator('[type="range"]').press('ArrowRight')
        expect(study.locator('output')).to_have_text('51%')
        study.locator('[type="checkbox"]').uncheck()
        assert study.evaluate('el=>el.scrollWidth<=el.clientWidth+1')
        page.locator('#study-nav a').first.click()
        page.locator('[data-pair="Cu / Ni2Si"]').click()
        delta = page.locator('#overview-panel cug-faces[delta]')
        expect(delta.locator('[data-group]')).to_have_count(48)
        delta.locator('[aria-label^="Cu(210) / δ(011)"]').click()
        expect(delta.locator('canvas')).to_have_attribute('data-file','Cu210_Ni2Si011_T2.extxyz')
        expect(delta.locator('.cg-readout')).to_contain_text('0.8850')
        page.locator('[data-pair="Cu / G-phase"]').click()
        faces = page.locator('#overview-panel cug-faces')
        expect(faces.locator('[data-group]')).to_have_count(36)
        faces.locator('[aria-label^="Cu(211) / G(111)"]').click()
        expect(faces.locator('canvas')).to_have_attribute('data-file','Cu211_G111_T4.extxyz')
        faces.locator('[data-mode="pair"]').click()
        faces.locator('[data-group="6"]').click()
        picker = faces.locator('select')
        expect(picker.locator('option')).to_have_count(4)
        picker.select_option(index=1)
        canvas = faces.locator('canvas')
        expect(canvas).to_have_attribute('data-file', re.compile(r'Cu110_G100_T[1-4]\.extxyz'))
        target = canvas.get_attribute('data-file').split('_',1)[1]
        faces.locator('[data-mode="slab"]').click()
        expect(canvas).to_have_attribute('data-file', target)
        expect(faces.locator('.cg-download')).to_have_attribute('href', '05_cug_faces/'+target)
        faces.locator('[data-tile]').click()
        expect(faces.locator('[data-tile]')).to_have_attribute('aria-pressed','true')
        faces.locator('a[href*="gphase-surface"]').click()
        library = page.locator('#cug-slab-library')
        expect(library.locator('[data-group]')).to_have_count(19)
        library.locator('[data-group]').last.click()
        expect(library.locator('canvas')).to_have_attribute('data-file','G311_T2.extxyz')
        assert library.evaluate('el=>el.scrollWidth<=el.clientWidth+1')
        page.goto(url+'periodic_pes.html')
        page.locator('#orientation').select_option('1')
        page.locator('#group-min').click()
        expect(page.locator('#orientation')).to_have_value('0')
        expect(page.locator('#minimum')).to_contain_text('0.0700')
        for layers_file in sorted((site/'02_interface_pes').glob('*.json')):
            key=layers_file.name.split('.')[0]
            layers=json.loads(layers_file.read_text())
            page.goto(url+'pes.html?record='+key)
            page.locator('.meta summary').click()
            for layer in layers:
                gap=f"{layer['gap']:.3f} Å"
                page.get_by_role('button',name=gap,exact=True).click()
                n=len(layer['gamma'])-1
                expect(page.locator('#u')).to_have_attribute('max',str(n))
                page.locator('#reference').click()
                expect(page.locator('#value')).to_have_text(f"{layer['gamma'][0][0]:.3f}")
                page.locator('#u').press('ArrowRight')
                expect(page.locator('#value')).to_have_text(f"{layer['gamma'][0][1]:.3f}")
                page.locator('#minimum').click()
                expect(page.locator('#delta')).to_have_text('0.000')
            page.locator('#twist-angle').press('ArrowRight')
            expect(page.locator('#value')).to_have_text('—')
        page.goto(url+'#interface')
        page.locator('#tab-solute').click()
        expect(page.locator('#tab-solute')).to_have_attribute('aria-selected', 'true')
    page.goto(url+'#cugphase-mpa?view=overview')
    page.locator('a[href="05_cug_faces/compare.html"]').click()
    expect(page.locator('.maps button')).to_have_count(84)
    expect(page.locator('#best tbody tr')).to_have_count(6)
    expect(page.locator('#Ni2Si-210-011')).to_have_text('1.152')
    page.locator('#all').click()
    expect(page.locator('#Ni2Si-210-011')).to_have_text('0.885')
    page.locator('#G-110-111').click()
    expect(page.locator('#detail')).to_contain_text('1.044708')
    page.locator('#base').click()
    expect(page.locator('#detail')).to_contain_text('1.046634')
    assert not errors, errors

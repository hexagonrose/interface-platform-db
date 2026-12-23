// Both the Surface and Interface views use the same relaxed EXTXYZ downloads.
class CuGFaces extends HTMLElement {
  static directory = document.currentScript.getAttribute('src').replace(/view\.js$/, '');
  connectedCallback() {
    const {faces, slabs, interfaces, model} = DB.cug_faces;
    this.slabOnly = this.hasAttribute('slabs-only');
    this.delta = this.hasAttribute('delta');
    this.phase = this.delta ? 'δ' : 'G';
    const material = this.delta ? 'δ-Ni₂Si' : 'G상';
    this.slab = this.slabOnly;
    this.tiled = false;
    const rows = this.slabOnly ? Object.values(slabs) : this.delta ? DB.cug_faces.delta : interfaces;
    const columns = this.slabOnly ? [...new Set(rows.map(r => r.termination))] : this.delta ? [...new Set(rows.map(r => r.Ni2Si))] : faces;
    const matrix = faces.map(face => columns.map(col => {
      const candidates = rows.filter(r => this.slabOnly ?
        r.G === face && r.termination === col : r.Cu === face && (r.G || r.Ni2Si) === col);
      return candidates.sort((a,b) => a.gamma_J_m2 - b.gamma_J_m2);
    }));
    this.groups = matrix.flat();
    const minima = this.groups.filter(group => group.length).map(group => group[0].gamma_J_m2);
    const low = Math.min(...minima), high = Math.max(...minima);
    const title = this.slabOnly ? 'G상 자유 슬랩의 표면에너지' : `Cu / ${material} 계면에너지`;
    const help = this.slabOnly ? '행은 G상 결정면, 열은 같은 면의 절단 위치입니다.' :
      `행은 Cu, 열은 ${material} 결정면입니다. 추가 탐색을 포함한 최저값을 누르면 구조가 표시됩니다.`;
    const table = matrix.map((line,i) => `
      <tr><th scope="row">(${faces[i]})</th>${line.map((group,j) => {
        if (!group.length) return '<td>—</td>';
        const r = group[0], value = r.gamma_J_m2;
        const alpha = .07 + .39*(high-value)/(high-low || 1);
        const name = this.slabOnly ? `G(${r.G}) T${r.termination}` : `Cu(${r.Cu}) / ${this.phase}(${r.G || r.Ni2Si})`;
        return `<td><button style="--fill:${alpha}" data-group="${i*columns.length+j}"
          aria-label="${name}, ${value.toFixed(4)} J/m²" aria-pressed="false">${value.toFixed(3)}</button></td>`;
      }).join('')}</tr>`).join('');
    this.innerHTML = `
      <div class="cg-left">
        <h2>${title} <small>J/m²</small></h2>
        <p>${help}</p>
        <table aria-label="${title}"><thead><tr><th>${this.slabOnly?'G / T':'Cu / '+this.phase}</th>
          ${columns.map(col=>`<th scope="col">${this.slabOnly?'T'+col:'('+col+')'}</th>`).join('')}
        </tr></thead><tbody>${table}</tbody></table>
        <div class="cg-scale"><span>${low.toFixed(3)}</span><i></i><span>${high.toFixed(3)} J/m²</span></div>
        <p>${model} · 0 K · 양면 평균<span class="cg-coverage"></span></p>
        <details><summary>계산 조건과 참조 에너지</summary>
          ${this.slabOnly ? '' : `<p>무진공 주기셀에서 Cu의 면내 격자를 고정하고 원자와 세 번째 셀 벡터를 완화했습니다. γ는 전체 에너지에서 Cu 벌크 에너지와 계면과 동일한 면내 변형을 준 ${material} 벌크 에너지를 빼고 계면 면적의 두 배로 나눈 값입니다.</p>
          <p>종결면마다 4 × 4 이동과 초기 간격 3개를 탐색한 뒤 ${this.delta?'두':'2개 또는 6개'} 시작점을 완화했습니다. 면 조합마다 정합 변형과 조사한 종결면 수가 다릅니다.</p>`}
          <p>T는 ${material} 각 면의 절단 위치입니다. ${this.delta?'':'자유 슬랩은 초기 진공 20 Å, 무변형 G상 벌크 기준이며 두 표면의 평균값입니다.'} 두께 수렴과 DFT 대조는 미검증입니다.</p>
        </details>
        <div class="cg-links">
          ${this.delta?'':this.slabOnly?'<a href="#cugphase-mpa?view=overview">Cu / G상 계면 비교</a>':'<a href="#gphase-surface-structures?view=slab">자유 슬랩 19개 비교</a>'}
          ${this.slabOnly?'':`<a href="${CuGFaces.directory}${this.delta?'delta':'interfaces'}.csv" download>계면 CSV</a>`}
          <a ${this.delta?'hidden':''} href="${CuGFaces.directory}slabs.csv" download>슬랩 CSV</a>
        </div>
      </div>
      <div class="cg-right">
        <div class="cg-tools">
          <div ${this.slabOnly||this.delta?'hidden':''}><button data-mode="pair">계면</button><button data-mode="slab">G상 슬랩</button></div>
          <select aria-label="${material} 종결면"></select>
        </div>
        <div class="cg-readout" aria-live="polite"><strong></strong><span></span></div>
        <div class="cg-stage">
          <canvas aria-label="완화한 원자 구조 · 드래그로 회전" tabindex="0"></canvas>
          <span role="status"></span>
          <div class="cg-angles"><button data-angle-cg="side">측면</button><button data-angle-cg="top">평면</button>
          <button data-angle-cg="reset">초기화</button>
          <button data-tile aria-pressed="false">면내 2×2</button></div>
        </div>
        <div class="cg-tools"><span class="cg-key"></span><a class="cg-download" download>구조 다운로드</a></div>
      </div>`;
    this.stage = this.querySelector('canvas');
    this.picker = this.querySelector('select');
    this.picker.onchange = () => this.show(this.group[this.picker.selectedIndex]);
    this.onclick = e => {
      const b = e.target.closest('button');
      if (!b) return;
      if (b.hasAttribute('data-group')) this.choose(b);
      if (b.dataset.mode && this.slab !== (b.dataset.mode === 'slab')) {
        this.slab = b.dataset.mode === 'slab';
        this.show(this.current);
      }
      if (b.hasAttribute('data-tile')) {
        this.tiled = !this.tiled;
        b.setAttribute('aria-pressed',this.tiled);
        this.projectCell();
      }
      if (b.dataset.angleCg) {
        this.orientation = {side:[0,0],top:[0,Math.PI/2],reset:[.27,.12]}[b.dataset.angleCg];
        this.draw();
      }
    };
    this.orientation = [.27,.12];
    orbit(this.stage,(dx,dy) => {
      this.orientation[0] += dx*.012;
      this.orientation[1] += dy*.012;
      this.draw();
    });
    this.stage.onkeydown = e => {
      if (!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(e.key)) return;
      e.preventDefault();
      this.orientation[e.key==='ArrowUp'||e.key==='ArrowDown'?1:0] +=
        e.key==='ArrowUp'||e.key==='ArrowLeft'?-.12:.12;
      this.draw();
    };
    this.observer = new ResizeObserver(()=>this.draw());
    this.observer.observe(this.stage);
    this.choose(this.querySelector('[data-group]'));
  }

  disconnectedCallback() {
    this.observer.disconnect();
    this.request?.abort();
  }

  choose(button) {
    this.querySelector('[data-group][aria-pressed=true]')?.setAttribute('aria-pressed','false');
    button.setAttribute('aria-pressed','true');
    this.group = this.groups[Number(button.dataset.group)];
    if (!this.slabOnly) {
      const total = this.delta ? 2 : Object.values(DB.cug_faces.slabs).filter(r=>r.G===this.group[0].G).length;
      this.querySelector('.cg-coverage').textContent = ` · 종결면 ${this.group.length}/${total}개 계산`;
    }
    this.picker.hidden = this.slabOnly;
    this.picker.disabled = this.group.length === 1;
    this.picker.replaceChildren(...this.group.map(r =>
      new Option(`종결면 T${r.termination} · 계면 ${r.gamma_J_m2.toFixed(4)} J/m²`)));
    this.show(this.group[0]);
  }

  async show(pair) {
    this.current = pair;
    const row = this.slab ? DB.cug_faces.slabs[`G${pair.G}_T${pair.termination}`] : pair;
    const file = CuGFaces.directory+row.file;
    const label = this.slab ? `G(${row.G}) T${row.termination} 표면` :
      `Cu(${row.Cu}) / ${this.phase}(${row.G || row.Ni2Si}) T${row.termination}`;
    const detail = this.slab ? `진공 ${row.vacuum_A.toFixed(1)} Å` :
      `${this.phase}상 주 변형률 ${row.eps1_pct.toFixed(2)}%, ${row.eps2_pct.toFixed(2)}%`;
    for (const button of this.querySelectorAll('[data-mode]')) {
      button.setAttribute('aria-pressed', (button.dataset.mode==='slab')===this.slab);
    }
    this.querySelector('.cg-readout strong').textContent = label+' · '+row.gamma_J_m2.toFixed(4)+' J/m²';
    this.querySelector('.cg-readout span').textContent = `${row.atoms}원자 · ${row.area_A2.toFixed(1)} Å² · ${detail}`;
    this.querySelector('.cg-download').href = file;
    this.querySelector('.cg-key').innerHTML = (this.delta?['Cu','Ni','Si']:this.slab?['Mn','Ni','Si']:['Cu','Mn','Ni','Si'])
      .map(el=>`<span><i style="background:${atomColors[el]}"></i>${el}</span>`).join('');
    this.request?.abort();
    const request = this.request = new AbortController();
    this.geometry = null;
    this.points = null;
    delete this.stage.dataset.file;
    this.stage.getContext('2d').clearRect(0,0,this.stage.width,this.stage.height);
    const status = this.querySelector('[role=status]');
    status.textContent = '구조를 불러오는 중…';
    try {
      const response = await fetch(file, {signal:request.signal});
      if (!response.ok) throw Error(response.status);
      const [count,header,...atoms] = (await response.text()).trim().split('\n');
      if (request.signal.aborted) return;
      if (+count !== row.atoms || atoms.length !== row.atoms) throw Error('atom count');
      const lattice = header.match(/Lattice="([^"]+)"/)[1].trim().split(/\s+/).map(Number);
      const cell = [lattice.slice(0,3), lattice.slice(3,6), lattice.slice(6,9)];
      const positions = [], symbols = [];
      for (const line of atoms) {
        const [symbol,x,y,z] = line.trim().split(/\s+/);
        positions.push([+x,+y,+z]);
        symbols.push(symbol);
      }
      this.geometry = {cell,positions,symbols};
      status.textContent = '';
      this.projectCell();
      this.stage.dataset.file = row.file;
    } catch(error) {
      if (!request.signal.aborted) status.textContent = '구조 로딩 실패 · 면을 다시 선택하세요.';
    }
  }

  projectCell() {
    if (!this.geometry) return;
    const n = this.tiled ? 2 : 1;
    const geom = repeated(this.geometry,n,n);
    const points = wrap(geom,true);
    // Keep the relaxed outer layers intact when they cross the periodic z seam.
    const c = geom.cell[2];
    points.forEach((p,i) => {
      const periods = Math.round((geom.positions[i][2]-p[2])/c[2]);
      for (let k=0;k<3;k++) p[k] += periods*c[k];
    });
    const center = [0,1,2].map(k=>points.origin[k]+geom.cell.reduce((sum,v)=>sum+v[k]/2,0));
    this.points = points.map((p,i)=>({p:p.map((v,k)=>v-center[k]),color:atomColors[geom.symbols[i]]}));
    this.draw();
  }

  draw() {
    if (!this.points) return;
    const canvas = this.stage, w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    canvas.width = Math.round(w*devicePixelRatio);
    canvas.height = Math.round(h*devicePixelRatio);
    const context = canvas.getContext('2d');
    context.scale(devicePixelRatio,devicePixelRatio);
    const points = this.points.map(({p,color})=>({p:rotateAt(p,this.orientation),color}));
    const span = k => 2*Math.max(...points.map(({p})=>Math.abs(p[k])))+3;
    const scale = Math.min((w-20)/span(0),(h-46)/span(1));
    points.sort((a,b)=>a.p[2]-b.p[2]);
    for (const {p,color} of points) {
      paintSphere(context,[w/2+p[0]*scale,h/2+15-p[1]*scale],scale,color);
    }
    drawAxes(p=>rotateAt(p,this.orientation),w,h,context);
  }
}
customElements.define('cug-faces',CuGFaces);

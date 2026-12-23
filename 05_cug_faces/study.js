class CuStudy extends HTMLElement {
  static directory = new URL('.', document.currentScript.src);
  async connectedCallback() {
    this.shape = this.getAttribute('mode') === 'precipitate-morphology';
    this.phase = 'G';
    this.textContent = '계산 결과를 불러오는 중…';
    try {
      const response = await fetch(new URL('study.json', CuStudy.directory));
      if (!response.ok) throw Error(response.status);
      this.data = await response.json();
    } catch {
      this.textContent = '계산 결과를 불러오지 못했습니다. 페이지를 새로 고쳐 주세요.';
      return;
    }
    if (!this.isConnected) return;
    this.innerHTML = `
      <div class="cs-results">
        <div class="cs-title"><h2>${this.shape?'입계 석출물 형상':'Cu{211} / Cu{110} 입계'}</h2>
          ${this.shape?'<div><button data-phase="G">G상</button> <button data-phase="delta">δ-Ni₂Si</button></div>':''}
        </div>
        <p>${this.shape?'연속막 대비 에너지 · meV/석출 원자':'접촉면당 평균 에너지 γ · J/m²'}</p>
        <div class="cs-bars"></div>
        <div class="cs-note" aria-live="polite"></div>
        <details><summary>계산 조건과 해석 범위</summary>
          ${this.shape?`<p>Cu{211} / Cu{110} 입계에서 각 초기 형상을 한 번씩 완화했습니다. 같은 상의 석출 원자 수를 고정하고 Cu 원자 수 차이를 벌크 에너지로 보정했습니다. 두 상의 기준 조성이 달라 상간 절대 안정성은 비교할 수 없습니다.</p>`:
          `<p>Cu의 면내 변형률을 1% 이하로 제한한 공통 셀 47개에서 막의 변형률이 2% 이하인 후보는 G{111} 11개, δ(001) 46개입니다. 이 중 같은 면내 셀 한 개를 사용하고 구조별 두 시작점 중 낮은 값을 표시합니다.</p>
          <p>입계 치환 항은 2γ − γ<sub>GB</sub>입니다. 2 nm 환산값은 여기에 정합 변형과 희석 Cu 고용체 기준 벌크 석출 항을 두께에 비례해 더한 추정값입니다.</p>`}
          <p>SevenNet-Omni (MPA) · 0 K · 주기셀 · DFT 검증 전</p>
        </details>
        <div class="cg-links"><a download href="${CuStudy.directory}${this.shape?'shapes':'boundary'}.csv">에너지 CSV</a>
          ${this.shape?'':`<a download href="${CuStudy.directory}matches.csv">정합 후보 204개 CSV</a>`}</div>
      </div>
      <div class="cs-view">
        <div class="cg-tools"><strong></strong><label><input type="checkbox" checked> Cu 표시</label></div>
        <div class="cs-stage"><canvas aria-label="완화 구조의 원자 단면"></canvas><span role="status"></span></div>
        <label class="cs-slice">단면 위치<input type="range" min="0" max="100" value="50"><output>50%</output></label>
        <div class="cg-tools"><span class="cg-key"></span><a download>구조 EXTXYZ</a></div>
      </div>`;
    this.stage = this.querySelector('canvas');
    this.cu = this.querySelector('[type=checkbox]');
    this.slider = this.querySelector('[type=range]');
    this.cu.onchange = () => this.draw();
    this.slider.oninput = () => {
      this.querySelector('output').value = this.slider.value+'%';
      this.draw();
    };
    this.onclick = e => {
      const button = e.target.closest('button');
      if (!button) return;
      if (button.dataset.phase) {
        this.phase = button.dataset.phase;
        this.chart(this.selected);
      } else if (button.dataset.item) this.select(button.dataset.item);
    };
    this.observer = new ResizeObserver(()=>this.draw());
    this.observer.observe(this.stage);
    this.chart(this.shape?'lens':'G');
  }

  disconnectedCallback() {
    this.request?.abort();
    this.observer?.disconnect();
  }

  chart(selection) {
    this.querySelectorAll('[data-phase]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.phase===this.phase));
    const labels = this.shape ? {sphere:'구형',lens:'편평 타원체',plate:'원판',film:'연속막'} :
      {dry:'빈 입계',G:'G{111}',delta:'δ(001)'};
    const data = this.shape ? this.data.shapes : this.data.boundary;
    this.rows = {};
    this.querySelector('.cs-bars').innerHTML = Object.entries(labels).map(([id,label])=>{
      const name = this.shape ? this.phase+'_'+id : id;
      const row = this.rows[id] = data.find(r=>r.name===name);
      const value = this.shape ? row.value : row.gamma;
      const width = 100*Math.abs(value)/(this.shape?45:1.35);
      return `<button data-item="${id}"><span>${label}</span><span class="cs-track"><i style="width:${width}%"></i></span><b>${value.toFixed(this.shape?2:4).replace('-','−')}</b></button>`;
    }).join('');
    this.select(selection);
  }

  async select(id) {
    this.selected = id;
    const r = this.rows[id];
    const phase = (this.shape?this.phase:id)==='G'?'G상':'δ-Ni₂Si';
    this.querySelectorAll('[data-item]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.item===id));
    const label = this.querySelector('[data-item][aria-pressed=true] span').textContent;
    this.querySelector('.cs-view strong').textContent = (this.shape?phase+' · ':'')+label+' · '+r.atoms.toLocaleString('en')+'원자';
    this.querySelector('.cs-note').innerHTML = this.shape ?
      `<b>${phase} · 석출 원자 ${r.n.toLocaleString('en')}개</b><br>법선 방향 분포 폭 ${r.width.toFixed(3)} nm · 네 형상 중 편평 타원체가 가장 낮음` :
      id==='dry'?'석출상이 없는 Cu 입계입니다. 두 막의 입계 치환 에너지를 계산할 때 기준으로 사용합니다.' :
      `<b>입계 치환 항 +${r.replace.toFixed(4)} J/m²</b><br>고용체 기준 2 nm 막 형성 추정값 ${r.estimate_2nm.toFixed(4)} J/m²`;
    this.cu.disabled = id==='dry';
    if (this.cu.disabled) this.cu.checked = true;
    const elements = id==='dry'?['Cu']:phase==='G상'?['Cu','Mn','Ni','Si']:['Cu','Ni','Si'];
    this.querySelector('.cg-key').innerHTML = elements.map(el=>`<span><i style="background:${atomColors[el]}"></i>${el}</span>`).join('');
    const url = new URL(r.file, CuStudy.directory);
    this.querySelector('.cs-view a').href = url;
    this.request?.abort();
    const request = this.request = new AbortController();
    this.points = null;
    delete this.stage.dataset.file;
    this.stage.getContext('2d').clearRect(0,0,this.stage.width,this.stage.height);
    const status = this.querySelector('[role=status]');
    status.textContent = '단면을 불러오는 중…';
    try {
      const response = await fetch(url,{signal:request.signal});
      if (!response.ok) throw Error(response.status);
      const [count,header,...atoms] = (await response.text()).trim().split('\n');
      if (request.signal.aborted) return;
      if (+count!==r.atoms || atoms.length!==r.atoms) throw Error('atom count');
      // Orthogonal in-plane vectors. Wrap the tilted third vector first.
      const [w,,,,l,,cx,cy,h] = header.match(/Lattice="([^"]+)"/)[1].split(/\s+/).map(Number);
      this.cell = [w,l,h];
      const wrap = (v,a)=>v-a*Math.floor(v/a);
      this.points = atoms.map(line=>{
        const [el,x,y,z] = line.split(' ');
        const k = Math.floor(z/h);
        return [wrap(x-k*cx,w),wrap(y-k*cy,l),z-k*h,el];
      });
      this.draw();
      this.stage.dataset.file = r.file;
      status.textContent = '';
    } catch {
      if (!request.signal.aborted) status.textContent = '단면 로딩 실패 · 구조를 다시 선택하세요.';
    }
  }

  draw() {
    if (!this.points) return;
    const c = this.stage, w = c.clientWidth, h = c.clientHeight;
    if (!w || !h) return;
    const dpr = Math.min(devicePixelRatio,2);
    c.width = Math.round(w*dpr);
    c.height = Math.round(h*dpr);
    const ctx = c.getContext('2d');
    ctx.scale(dpr,dpr);
    const [a,b,height] = this.cell, repeat = this.shape?1:2;
    const scale = Math.min((w-18)/(a*repeat),(h-42)/height);
    const offset = b*this.slider.value/100;
    const slice = [];
    for (const [x,y,z,el] of this.points) {
      if (!this.cu.checked && el==='Cu') continue;
      const dy = y-offset-b*Math.round((y-offset)/b);
      if (Math.abs(dy)<2.5) slice.push([x,dy,z,el]);
    }
    slice.sort((a,b)=>b[1]-a[1]);
    for (const [x,,z,el] of slice) {
      ctx.globalAlpha = el==='Cu' && !this.cu.disabled ? .58 : 1;
      for (let i=0;i<repeat;i++) {
        paintSphere(ctx,[w/2+(x+a*(i-repeat/2))*scale,(h-22)/2+(height/2-z)*scale],scale,atomColors[el]);
      }
    }
    ctx.globalAlpha = 1;
    ctx.fillStyle = getComputedStyle(c).color;
    ctx.fillRect(14,h-16,10*scale,2);
    ctx.font = '12px system-ui';
    ctx.fillText('1 nm',21+10*scale,h-11);
    ctx.textAlign = 'right';
    ctx.fillText('단면 두께 0.5 nm'+(repeat===2?' · 가로 2회 반복':''),w-14,h-11);
  }
}
customElements.define('cu-study',CuStudy);

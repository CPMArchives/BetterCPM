// BetterJOUR/NAL session adapter for the Standard website. GPL-2.0-or-later.
(() => {
  const byId = id => document.getElementById(id);
  const open = byId('try-live'), dialog = byId('live'), screen = byId('live-screen');
  const keys = byId('live-keys'), state = byId('live-state'), reset = byId('live-reset');
  const inline = byId('inline-console'), glass = inline.querySelector('.glass');
  const inlineState = byId('inline-state');
  const buttons = [...dialog.querySelectorAll('[data-run]')];
  let vm, terminal, timer, factory, loading = false, running = false, failed = false;

  async function loadFactory() {
    if (!window.DecompressionStream) throw Error('This browser needs gzip stream support.');
    if (!window.Machine) {
      await new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.src = 'live/journal.js';
        script.onload = resolve;
        script.onerror = () => reject(Error('Could not load the Journal emulator.'));
        document.head.append(script);
      });
    }
    const reply = await fetch('live/standard-1.4.1.bin');
    if (!reply.ok) throw Error('Disk download failed.');
    const bytes = await new Response(reply.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
    const hex = Array.from(digest, b => b.toString(16).padStart(2,'0')).join('');
    if (hex !== '976f2667d35855e987f8112b2f7c1a7fb5f2e7ec8e0d10a0278fbead75ab4fb5')
      throw Error('Disk verification failed.');
    const table = new DataView(bytes);
    let offset = 16;
    const drives = Array.from({length:4}, (_, i) => {
      const size = table.getUint32(i*4, true);
      const drive = new Uint8Array(bytes, offset, size);
      offset += size;
      return drive;
    });
    if (offset !== bytes.byteLength) throw Error('Invalid disk sizes.');
    return drives;
  }

  // Keep BASIC scrollback and handle the cursor and erase sequences used by TED.
  function display() {
    let lines = [''], row = 0, col = 0, escape = '', dirty = true, visible = true;
    function emit(byte) {
      const c = byte & 127, ch = String.fromCharCode(c);
      dirty = true;
      if (c === 27) { escape = ch; return; }
      if (escape) {
        escape += ch;
        if (escape === '\x1b[' || (escape.length < 24 && /[0-9;?]/.test(ch))) return;
        const code = escape;
        escape = '';
        if (code === '\x1b[2J') { lines = ['']; row = col = 0; }
        if (code === '\x1b[K') lines[row] = lines[row].slice(0,col);
        if (code === '\x1b[?25l') visible = false;
        if (code === '\x1b[?25h') visible = true;
        const position = /^\x1b\[(\d*)(?:;(\d*))?H$/.exec(code);
        if (position) {
          row = Math.max(0,lines.length-24) + Math.min(24,Number(position[1])||1)-1;
          col = Math.min(80,Number(position[2])||1)-1;
          while (lines.length <= row) lines.push('');
        }
        return;
      }
      if (c === 13) col = 0;
      else if (c === 10) {
        col = 0;
        if (++row === lines.length) lines.push('');
        if (lines.length > 1200) { lines.shift(); row--; }
      } else if (c === 8) col = Math.max(0,col-1);
      else if (c === 9) col = Math.min(4096,col+8-col%8);
      else if (c === 12 || c === 28) { lines = ['']; row = col = 0; }
      else if (c >= 32 && c < 127 && col < 4096) {
        const line = lines[row];
        lines[row] = line.slice(0,col).padEnd(col) + ch + line.slice(col+1);
        col++;
      }
    }
    function paint(halted) {
      if (!dirty && !halted) return;
      dirty = false;
      const line = lines[row].padEnd(col), cursor = document.createElement('mark');
      cursor.textContent = line[col] || ' ';
      const before = lines.slice(0,row).concat(line.slice(0,col)).join('\n');
      const after = [line.slice(col+1), ...lines.slice(row+1)].join('\n');
      if (!visible || halted) screen.textContent = lines.join('\n');
      else screen.replaceChildren(before,cursor,after);
      screen.scrollTop = screen.scrollHeight;
      if (cursor.isConnected && cursor.offsetLeft > screen.scrollLeft + screen.clientWidth - 25)
        screen.scrollLeft = cursor.offsetLeft - screen.clientWidth + 40;
      if (col < 10) screen.scrollLeft = 0;
    }
    return {emit,paint};
  }

  function status(label) {
    if (state.textContent !== label) state.textContent = label;
    if (inlineState.textContent !== label) inlineState.textContent = label;
    reset.disabled = loading;
    for (const button of buttons)
      button.disabled = !vm || failed || vm.proc.halted || (running && button.dataset.run !== 'ctrl');
  }
  function fail(error) {
    failed = true;
    running = false;
    status('Stopped');
    screen.textContent += '\n' + error.message + '\nUse Reset disks to retry.';
    screen.scrollTop = screen.scrollHeight;
  }
  function tick() {
    clearTimeout(timer);
    if (document.hidden || !vm || failed) return;
    try {
      const until = performance.now()+12;
      while (running && performance.now() < until) {
        const waiting = vm.run(24000);
        running = !vm.proc.halted && (!waiting || vm.queue.length > 0);
      }
      terminal.paint(vm.proc.halted);
      status(vm.proc.halted ? 'Halted · Reset disks to boot' : running ? 'Running…' : 'Ready · cpmsim / 56 KiB');
      if (running) timer = setTimeout(tick,0);
    } catch (error) { fail(error); }
  }
  function focus() { keys.focus({preventScroll:true}); }
  function send(text) {
    if (!vm || vm.proc.halted || failed) return;
    for (const c of text.slice(0,4096))
      if (c.charCodeAt(0)<128 && vm.queue.length<4096) vm.queue.push(c.charCodeAt(0));
    running = true;
    tick();
  }
  let disks;
  function start() {
    clearTimeout(timer);
    terminal = display();
    vm = Machine(disks,terminal.emit);
    running = true;
    tick();
  }
  async function boot() {
    if (loading) return;
    loading = true;
    failed = false;
    vm = null;
    screen.textContent = 'BetterCP/M Standard 1.4.1\nPreparing 4 temporary disks…';
    status('Loading…');
    try {
      factory ??= await loadFactory();
      disks = factory.map(d => d.slice());
      loading = false;
      start();
    } catch (error) { loading = false; fail(error); }
  }
  open.onclick = () => {
    focus();
    inline.parentElement.scrollIntoView({block:'center'});
  };
  byId('expand-console').onclick = () => {
    byId('expanded-console').append(glass);
    dialog.showModal();
    screen.scrollTop = screen.scrollHeight;
    focus();
  };
  byId('live-close').onclick = () => dialog.close();
  dialog.onclose = () => {
    if (dialog.open) return;
    inline.append(glass);
    screen.scrollTop = screen.scrollHeight;
  };
  document.addEventListener('visibilitychange', tick);
  reset.onclick = () => {
    if (!vm || confirm('Discard all browser disk changes and restart Standard?')) boot();
    focus();
  };
  screen.onfocus = focus;
  screen.onclick = focus;
  for (const button of buttons) button.onclick = () => {
    focus();
    send(button.dataset.run === 'ctrl' ? '\x03' : button.dataset.run+'\r');
  };
  keys.onkeydown = e => {
    if (e.altKey || e.metaKey || e.isComposing || e.key === 'Tab') return;
    const special = {Enter:13,Backspace:8,Delete:127,ArrowLeft:19,ArrowRight:4,ArrowUp:11,ArrowDown:10};
    const code = special[e.key] ?? (e.key.length===1 ?
      (e.ctrlKey ? e.key.toUpperCase().charCodeAt(0)&31 : e.key.charCodeAt(0)) : null);
    if (code == null || code>127) return;
    e.preventDefault();
    send(String.fromCharCode(code));
  };
  keys.onbeforeinput = e => {
    if (e.inputType === 'deleteContentBackward') { e.preventDefault(); send('\b'); }
  };
  // Ctrl-J and ArrowDown send LF for history. Normalize only text input and paste.
  const sendText = text => send(text.replace(/\r?\n/g,'\r'));
  keys.oninput = () => { const text = keys.value; keys.value = ''; if (text) sendText(text); };
  keys.onpaste = e => { e.preventDefault(); sendText(e.clipboardData.getData('text')); };
  boot();
})();

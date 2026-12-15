'use strict';

// The initial console authenticates the browser. Only explicitly scoped requests
// go to a child service. Pin the route for the lifetime of this page.
const workspace = (() => {
  let current, choices, health, pending = false;
  const text = (en, zh) => state.locale === 'zh-CN' ? zh : en;
  const dialog = () => $('#target-dialog');
  const remote = () => $('#target-form').elements['target-mode'].value === 'ssh';
  const selectedRemote = () => current?.mode === 'ssh';
  const scoped = key => current?.id && current.id !== 'default' ? current.id + '.' + key : key;
  const storage = {
    getItem: key => localStorage.getItem(scoped(key)),
    setItem: (key, value) => localStorage.setItem(scoped(key), value),
    removeItem: key => localStorage.removeItem(scoped(key))
  };

  function url(path) {
    if (!current || !path.startsWith('/api/')) throw Error(t('disconnected'));
    if (path.startsWith('/api/targets/' + current.id + '/download?')) return path;
    return current.id === 'default' ? path : '/api/targets/' + current.id + path.slice(4);
  }

  async function control(options = {}, tail = '') {
    const response = await fetch('/api/targets' + tail, {credentials:'same-origin', ...options});
    const data = await response.json();
    if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail :
      text('Check the host, port and folder.','请检查主机、端口和工作区目录。'));
    return data;
  }

  const select = value => control({method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({mode:value.mode, root:value.root, host:value.host, port:value.port,
      ...(value.mode==='ssh' && value.sif_only ? {sif_only:true} : {}),
      ...(value.mode==='ssh' && value.password ? {password:value.password} : {})})});

  function label() {
    if (!choices) return;
    const picker = $('#target-picker');
    picker.hidden = false;
    picker.dataset.offline = !current?.connected;
    $('#target-name').textContent = selectedRemote() ? current.host : t('local');
    picker.title = current?.root || t('targetTitle');
    const summary = $('#target-runtime');
    summary.textContent = '';
    $('#retry-core').hidden = !selectedRemote() || !remote() || health?.core?.status !== 'failed';
    $('#retry-core').textContent = text('Retry base image','重试当前服务器的基础镜像');
    if (health && current?.mode === $('#target-form').elements['target-mode'].value) {
      const docker = health.docker;
      summary.textContent = health.sif_only ? text('Native SIF','原生 SIF') : 'Docker · ' + (docker.status === 'ready' ? docker.version : text('Unavailable','不可用'));
      if (health.core) summary.textContent += '   /   ' + ({
        building:text('Preparing base image…','正在准备基础镜像…'),
        ready:text('Base image ready','基础镜像已就绪'),
        failed:health.core.code === 'E_CORE_ARCHIVE'
          ? text('Reconnect with the full archive to restore the image.','请使用完整安装包重新连接，恢复离线核心镜像。')
          : text('Check .biopack-remote/core-*.log or reconnect with the offline kit.','请检查 .biopack-remote/core-*.log，或使用完整离线包重连。')
      })[health.core.status];
    }
    $('#model-scope').hidden = !selectedRemote();
    if (selectedRemote()) $('#model-scope').textContent = current.host + ' · ' + text(
      'Containers run on this server. Codex Desktop uses this computer. Other providers and saved API keys use the server.',
      '容器在服务器运行。Codex Desktop 使用本机登录，其他模型和填写的 API 密钥由服务器使用。');
  }

  function fields() {
    const ssh = remote();
    const remembered = choices.recent[ssh ? 'ssh' : 'local'];
    $('#remote-fields').hidden = !ssh;
    $('#ssh-sif-row').hidden = !ssh;
    $('#ssh-sif').checked = ssh && (remembered?.sif_only || $('#image-format').value==='sif');
    $('#target-host').disabled = $('#target-port').disabled = $('#target-password').disabled = !ssh;
    $('#target-password').value = '';
    $('#target-host').value = remembered?.host || '';
    $('#target-port').value = remembered?.port || 22;
    $('#target-reset').hidden = ssh;
    $('#target-root').value = current?.mode === (ssh ? 'ssh' : 'local') ? current.root : remembered?.root || '';
    $('#target-root').placeholder = ssh ? '/home/user/biopack' : choices.default;
    $('#target-hint').textContent = ssh ? text(
      'Verify the SSH host key first. Passwords are not saved. Linux needs Git and Docker, or Apptainer/SingularityCE for SIF only. The full package transfers Python, dependencies and the core image on first use (x86_64 Linux, glibc).',
      '请先核实 SSH 主机指纹。密码不保存。服务器需有 Git 和 Docker，仅 SIF 可使用 Apptainer 或 SingularityCE。完整包首次连接时按需传输独立 Python、依赖和核心镜像（x86_64 Linux，glibc），请保持连接。')
      : text('Choose an empty folder for uploads, image archives and results. Existing work stays in its original folder. Docker manages its own storage.',
             '选择空目录存放上传文件、镜像归档和结果。原有内容留在原目录。Docker 自身的存储位置保持不变。');
    $('#target-apply').textContent = ssh ? text('Connect & set up','连接并配置') : text('Use this folder','使用此目录');
    $('#target-result').textContent = '';
    label();
  }

  function open() {
    if (!pending) {
      $('#target-form').elements['target-mode'].value = current?.mode || 'local';
      fields();
    }
    if (!dialog().open) dialog().showModal();
  }

  function offline() {
    if (!current) return;
    current.connected = false;
    health = null;
    state.connected = false;
    route();
    label();
    $('#connection-state').textContent = t('disconnected');
    notice(text('Workspace unavailable. Reconnect in Run location.','工作区已断开，请在「运行位置」重新连接。'));
  }

  async function start() {
    choices = await control();
    const pinned = new URLSearchParams(location.search).get('workspace');
    current = !pinned ? choices.selected : pinned === 'default' ?
      {id:'default',mode:'local',root:choices.default,connected:true} :
      Object.values(choices.recent).find(x => x.id === pinned);
    if (current?.mode === 'local' && !current.connected) {
      try { current = await select(current); } catch (error) { open(); throw error; }
    }
    label();
    if (!current?.connected) {
      open();
      throw Error(text('Confirm the run location to reconnect.','请确认运行位置后重新连接。'));
    }
    health = await api('/api/health');
    const format=$('#image-format');
    if(health.sif_only){format.value='sif';format.dispatchEvent(new Event('change'))}
    format.disabled=!!health.sif_only;
    label();
    state.conversation = storage.getItem('biopack.studio.conversation');
    if (health.core?.status === 'building') pollCore();
    if (health.core && health.core.status !== 'ready') open();
  }

  function pollCore() {
    setTimeout(async () => {
      if (!current.connected) return;
      try {
        health = await api('/api/health');
        label();
        if (health.core?.status === 'building') pollCore();
        else if (health.core?.status === 'failed') notice($('#target-runtime').textContent);
      } catch (error) { fail(error); }
    }, 10000);
  }

  function install() {
    $('#retry-core').addEventListener('click', async () => {
      try {
        health.core = await api('/api/health/prepare-core', {});
        label();
        if (health.core.status === 'building') pollCore();
      } catch (error) { $('#target-result').textContent = error.message; }
    });
    $('#target-picker').addEventListener('click', open);
    $('#target-close').addEventListener('click', () => dialog().close());
    const clearPassword = () => { $('#target-password').value = ''; };
    dialog().addEventListener('close', clearPassword);
    window.addEventListener('pagehide', clearPassword);
    for (const id of ['#target-host','#target-port']) $(id).addEventListener('input', clearPassword);
    dialog().addEventListener('cancel', e => { if (pending) e.preventDefault(); });
    $('#target-reset').addEventListener('click', () => { $('#target-root').value = choices.default; });
    $$('input[name="target-mode"]').forEach(e => e.addEventListener('change', fields));
    $('#target-form').addEventListener('submit', async e => {
      e.preventDefault();
      if (pending) return;
      const ssh = remote(), result = $('#target-result');
      result.className = '';
      result.textContent = ssh ? text('Checking SSH and preparing the server. The first setup can take several minutes…',
                                      '正在检查 SSH 并准备服务器。首次安装可能需要几分钟…') : t('working');
      pending = $('#target-inputs').disabled = $('#target-close').disabled = true;
      try {
        const connecting = select({mode:ssh ? 'ssh' : 'local',root:$('#target-root').value.trim(),
                                   host:ssh ? $('#target-host').value.trim() : '',port:ssh ? Number($('#target-port').value) : 22,
                                   sif_only:ssh && $('#ssh-sif').checked,password:ssh ? $('#target-password').value : ''});
        clearPassword();
        const next = await connecting;
        if (selectedRemote() && current.id !== next.id) {
          await control({method:'DELETE'}, '/' + current.id).catch(() => {});
        }
        const destination = new URL(location.href);
        destination.searchParams.set('workspace', next.id);
        destination.hash = location.hash.split('/')[0] || '#packaging';
        if (location.search === destination.search) location.reload();
        else location.replace(destination);
      } catch (error) {
        clearPassword();
        pending = $('#target-inputs').disabled = $('#target-close').disabled = false;
        result.className = 'error';
        result.textContent = error.message;
      }
    });
  }
  return {url, storage, install, start, label, offline, selectedRemote, initialized:() => !!choices};
})();

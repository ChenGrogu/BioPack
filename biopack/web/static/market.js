'use strict';

// Market entries are public environments. Keep them separate from validated workflows.
const imageMarket = (() => {
  let images, settings, jobs = {}, active = false, loading = false, shownLanguage, directoryError;
  let timer, request = 0, inLibrary = false;
  const byId = new Map();
  const txt = (en, zh) => state.locale === 'zh-CN' ? zh : en;
  const running = job => ['queued','downloading','cancelling','importing'].includes(job?.status);
  const importing = () => Object.values(jobs).some(job => running(job) && job.action === 'import');
  const owner = id => state.methods.find(m => m.base_images?.some(item => item.id === id));

  function route(page, part) {
    if (!state.connected || page !== 'library' || !state.methodsLoaded) {
      active = inLibrary = false;
      if (!state.connected || !importing()) clearTimeout(timer);
      return;
    }
    const wasActive = active;
    const entered = !inLibrary;
    inLibrary = true;
    active = part === 'base-images' || (!part && !state.methods.length);
    $('#method-count').textContent = state.methods.length;
    $('#method-panel').hidden = active;
    $('#market-panel').hidden = $('#market-settings').hidden = !active;
    $('#tab-images').setAttribute('aria-pressed',String(active));
    $('#tab-methods').setAttribute('aria-pressed',String(!active));
    if (!images && !loading) refresh(true);
    else if (active && images && (!wasActive || shownLanguage !== state.locale)) {
      render();
      refresh();
    }
    else if (!active && images && (wasActive || entered) && !loading) refresh();
    if (!active && !importing()) clearTimeout(timer);
  }

  function schedule() {
    clearTimeout(timer);
    if (state.connected && (importing() || active && Object.values(jobs).some(running)))
      timer = setTimeout(() => refresh(), 1500);
  }

  async function refresh(full = false) {
    const ticket = ++request;
    loading = true;
    try {
      const result = await api(full ? '/api/market' : '/api/market/status');
      if (ticket !== request) return;
      if (full) images = result.images;
      const changed = settings?.directory !== result.settings.directory || settings?.prefix !== result.settings.prefix;
      jobs = result.jobs;
      directoryError = result.directory_error;
      settings = result.settings;
      $('#image-count').textContent = images.length;
      if (result.imports?.some(id => !owner(id))) await loadMethods();
      if (ticket !== request) return;
      if (active) {
        if (full || changed || $('#market-filter').value || !byId.size) render();
        else {
          for (const [key, row] of byId) update(row, jobs[key]);
          summary();
        }
      }
    } catch (error) {
      fail(error);
    } finally {
      if (ticket === request) { loading = false; schedule(); }
    }
  }

  function summary() {
    const count = Object.values(jobs).filter(running).length;
    const note = txt('Linux/amd64 · Download an OCI archive, then import it into Docker if needed.',
      'Linux/amd64 · 按需下载 OCI 归档，下载后可导入 Docker。');
    $('#market-summary').textContent = directoryError || byId.size + ' / ' + images.length + '   ·   ' +
      (count ? count + ' ' + txt('in progress','项进行中') + '   ·   ' : '') + note;
    $('#market-settings').disabled = !!count;
  }

  function render() {
    if (!settings || !images) return;
    shownLanguage = state.locale;
    $('#market-host').textContent = workspace.selectedRemote() ? t('remote') : t('local');
    $('#market-directory').textContent = settings.directory;
    $('#market-source').textContent = settings.prefix || txt('Docker Hub · Direct','Docker Hub 直连');
    const search = $('#market-search').value.trim().toLowerCase();
    const device = $('#market-device').value;
    const filter = $('#market-filter').value;
    const expanded = new Set([...byId.entries()].filter(([,row])=>row.details.open).map(([id])=>id));
    const list = clear($('#market-list'));
    byId.clear();
    for (const item of images) {
      const job = jobs[item.id];
      if (device && device !== item.device) continue;
      if (filter === 'saved' && !job?.saved || filter === 'new' && (job?.saved || running(job)) ||
          filter === 'active' && !running(job)) continue;
      if (search && ![item.name,item.package,item.version,item.repository,item.tag,item.description,
          ...(item.domains || [])].join(' ').toLowerCase().includes(search)) continue;
      const card = node('article',undefined,'market-row');
      const details = node('details');
      const top = node('summary');
      const name = node('strong',item.name);
      const badge = node('span',item.device,'market-chip');
      if (item.device === 'GPU') badge.classList.add('gpu');
      const label = node('span',/^[a-f0-9]{40}$/.test(item.version) ? item.version.slice(0,9) : item.version,'market-version');
      label.title = item.version;
      top.append(name,badge,label);
      if (item.external_resources) top.append(node('span',
        txt('Extra resources','另需资源')+' × '+item.external_resources,'market-extra'));
      details.append(top);
      const info = node('div',undefined,'market-info');
      if (state.locale === 'zh-CN' && item.description) info.append(node('p',item.description));
      info.append(node('code',item.repository+':'+item.tag),node('code',item.digest));
      const links = node('div',undefined,'actions');
      links.append(safeLink(txt('Docker Hub guide','使用说明'),'https://hub.docker.com/r/'+item.repository));
      if (item.upstream) links.append(safeLink(txt('Upstream project','上游项目'),item.upstream));
      const path = node('p');
      info.append(links,path);
      details.append(info);
      details.open = expanded.has(item.id);
      const status = node('div',undefined,'market-status');
      const button = node('button',undefined,'secondary');
      button.type = 'button';
      const reimport = node('button',txt('Import again','重新导入 Docker'),'secondary');
      reimport.type = 'button';
      links.append(reimport);
      const row = {item,details,path,status,button,reimport};
      reimport.onclick = () => submit(row, true);
      button.addEventListener('click', () => submit(row));
      byId.set(item.id,row);
      update(row,job);
      card.append(details,status,button);
      list.append(card);
    }
    if (!byId.size) list.append(node('p',txt('No matching images.','暂无符合条件的镜像。'),'empty'));
    summary();
  }

  function update(row, job) {
    const {item, path, status, button} = row;
    const busy = running(job);
    const failed = job?.status === 'failed';
    const imported = !!owner(item.id);
    const saved = job?.saved;
    row.reimport.hidden = !(imported && saved && !busy && !failed);
    row.reimport.disabled = busy;
    const bytes = item.size_bytes ? size(item.size_bytes) : '';
    path.textContent = job?.path || '';
    clear(status);
    if (busy) {
      const percent = job.total ? Math.floor(job.received * 100 / job.total) : 0;
      const label = {queued:t('queued'),importing:txt('Importing…','正在导入…'),
        cancelling:txt('Cancelling…','正在取消…'),downloading:percent ? percent+'% · '+size(job.received)+' / '+size(job.total) : txt('Connecting…','正在连接…')};
      status.append(node('span',label[job.status]));
      if (job.status === 'downloading' && job.total) {
        const progress = node('progress');
        progress.max = job.total;
        progress.value = job.received;
        progress.setAttribute('aria-label',item.name);
        status.append(progress);
      }
    } else if (failed) status.append(node('span',job.message,'error'));
    else if (imported || saved) status.append(node('b',imported ? txt('Imported','已导入') : t('downloaded')));
    else status.append(node('span',job?.status === 'cancelled' ? t('cancelled')+' · '+bytes : bytes));
    if (saved && !busy) status.append(node('small',job.path));
    button.disabled = !!directoryError || busy && (job.action === 'import' || job.status === 'cancelling');
    button.textContent = imported && saved && !busy && !failed ? txt('View method','查看方法') :
      busy ? (job.action === 'import' ? txt('Importing','导入中') : t('cancel')) :
      saved ? txt('Import to Docker','导入 Docker') : failed ? txt('Retry','重试') : txt('Pull','拉取');
    button.setAttribute('aria-label',button.textContent+' '+item.name+' '+item.device);
  }

  async function submit(row, reimport = false) {
    const key = row.item.id;
    const job = jobs[key];
    const method = owner(key);
    if (!reimport && method && job?.saved && !running(job) && job.status !== 'failed') {
      $('#method-search').value = $('#scene-filter').value = $('#task-filter').value = '';
      location.hash = '#library/' + method.method_id;
      renderMethods();
      return;
    }
    const operation = running(job) ? 'cancel' : job?.saved ? 'import' : 'download';
    if (operation === 'import' && location.hash === '#library')
      history.replaceState(null,'','#library/base-images');
    row.button.disabled = row.reimport.disabled = true;
    notice('');
    try {
      await api('/api/market/'+key+'/'+operation, operation === 'cancel' ? {} :
        {directory:settings.directory, prefix:settings.prefix});
    } catch (error) {fail(error)}
    finally { if (state.connected) await refresh(); }
  }

  function methodImages(m, body) {
    if (!m.base_images?.length) return;
    const section = node('div',undefined,'method-images');
    section.append(node('h3',txt('Imported base images','已导入的基础镜像')));
    for (const item of m.base_images) {
      const line = node('div',undefined,'actions');
      const reference = item.repository + ':' + item.tag;
      const copy = node('button',txt('Copy image name','复制镜像名'),'secondary');
      copy.onclick = async () => {
        try { await navigator.clipboard.writeText(reference); copy.textContent = t('copied'); }
        catch (error) { fail(error); }
      };
      line.append(node('span',item.device,'tag'),node('code',reference),copy,
                  safeLink(txt('Usage guide','使用说明'),'https://hub.docker.com/r/'+item.repository));
      if (item.upstream) line.append(safeLink(txt('Upstream project','上游项目'),item.upstream));
      if (item.external_resources) line.append(node('span',txt('Extra resources','另需资源')+' × '+item.external_resources,'market-extra'));
      section.append(line);
    }
    if (!m.capabilities.length) section.append(node('p',txt(
      'This is a software environment. No packaged workflow or example has been registered for it.',
      '当前仅有软件环境，尚未登记带标准接口的工作流和运行示例。'),'hint'));
    body.append(section);
  }

  function custom() {
    const show = $('#market-origin').value === 'custom';
    $('#market-prefix-label').hidden = !show;
    $('#market-prefix').required = show;
    $('#market-prefix').disabled = !show;
    $('#market-tip').textContent = $('#market-origin').value ? txt(
      'Use a trusted public HTTPS registry. It will see the image requested. BioPack checks the published digests.',
      '请选择可信的 HTTPS 公共中转。中转站会看到请求的镜像名，BioPack 会按发布摘要校验内容。') :
      txt('Leave the folder blank to use the workspace images folder. Existing files stay where they are.',
          '目录留空使用工作区下的 images 文件夹。更改目录不会移动已有文件。');
  }

  function open() {
    if (!settings) return refresh(true);
    const folder = $('#market-folder');
    $('#market-folder-label').textContent = workspace.selectedRemote() ?
      txt('Server download folder','服务器下载目录') : txt('Local download folder','本机下载目录');
    folder.value = settings.directory;
    folder.placeholder = settings.default_directory;
    const select = clear($('#market-origin'));
    select.add(new Option(txt('Docker Hub · Direct','Docker Hub 直连'),''));
    for (const host of settings.mirrors) select.add(new Option(host,host));
    select.add(new Option(txt('Custom prefix…','自定义前缀…'),'custom'));
    select.value = !settings.prefix || settings.mirrors.includes(settings.prefix) ? settings.prefix : 'custom';
    $('#market-prefix').value = select.value === 'custom' ? settings.prefix : '';
    $('#market-error').textContent = '';
    custom();
    $('#market-dialog').showModal();
  }

  function install() {
    $('#tab-images').onclick = () => { location.hash = '#library/base-images'; };
    $('#tab-methods').onclick = () => { location.hash = '#library/methods'; };
    $('#market-search').oninput = render;
    $('#market-device').onchange = $('#market-filter').onchange = render;
    $('#market-settings').onclick = open;
    $('#market-origin').onchange = custom;
    $('#market-dismiss').onclick = () => $('#market-dialog').close();
    $('#market-form').onsubmit = async event => {
      event.preventDefault();
      const origin = $('#market-origin').value;
      const prefix = origin === 'custom' ? $('#market-prefix').value.trim() : origin;
      $('#market-confirm').disabled = true;
      try {
        if (origin === 'custom' && !prefix) throw Error(t('mirrorPrefix'));
        await api('/api/market/settings',{directory:$('#market-folder').value.trim(),prefix},'PUT');
        $('#market-dialog').close();
        notice('');
        await refresh();
      } catch (error) { $('#market-error').textContent = error.message; }
      finally { $('#market-confirm').disabled = false; }
    };
  }
  return {install, route, methodImages};
})();

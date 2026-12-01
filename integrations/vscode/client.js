'use strict';
const fs = require('node:fs/promises');
const path = require('node:path');
const os = require('node:os');

function validateConnection(value) {
  const url = new URL(value.url);
  if (url.protocol !== 'http:' || !['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname) || url.username || url.password || typeof value.token !== 'string' || value.token.length < 20) throw new Error('只支持本机 BioPack 服务及有效令牌');
  return {url: url.origin, token: value.token};
}
async function readConnection(filename) {
  return validateConnection(JSON.parse(await fs.readFile(filename || path.join(os.homedir(), '.biopack', 'connection.json'), 'utf8')));
}
class Client {
  constructor(connection) { Object.assign(this, validateConnection(connection)); }
  async request(endpoint, options = {}) {
    const headers = {...options.headers, Authorization: 'Bearer ' + this.token};
    if (options.body && !(options.body instanceof FormData)) {headers['Content-Type'] = 'application/json'; options.body = JSON.stringify(options.body);}
    const response = await fetch(this.url + '/api' + endpoint, {...options, headers, signal: AbortSignal.timeout(300000), redirect: 'error'});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail || data));
    return data;
  }
  async upload(filename) {
    const stat = await fs.stat(filename);
    if (!stat.isFile() || stat.size > 50 * 1024 * 1024) throw new Error('编辑器快捷上传仅接受 50 MiB 以下的 PDF；大文件请用网页');
    const data = new FormData(); data.append('file', new Blob([await fs.readFile(filename)], {type:'application/pdf'}), path.basename(filename));
    return this.request('/uploads', {method:'POST', body:data});
  }
}
module.exports = {Client, readConnection, validateConnection};

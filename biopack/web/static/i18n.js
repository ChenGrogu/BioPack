/* Local UI text only. Source text, requests, logs and model replies are never translated. */
'use strict';
window.BioPackI18n=(()=>{
  const storageKey='biopack.locale', supported=new Set(['en','zh-CN']);
  let locale='en';try{const saved=localStorage.getItem(storageKey);if(supported.has(saved))locale=saved;}catch{}
  const translations=window.BioPackTranslations;
  const pattern=new RegExp(Object.keys(translations).sort((a,b)=>b.length-a.length).map(k=>k.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('|'),'g');
  function t(source){return locale==='zh-CN'?source:String(source).replace(pattern,key=>translations[key]);}
  function markup(source){
    // Static application markup only. Interpolated API/user values never enter
    // this function. Explicit bindings let dynamic form labels switch in place.
    const esc=s=>s.replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;');
    source=source.replace(/<option([^>]*)>([^<>]*[\u3400-\u9fff][^<>]*)<\/option>/g,
      (_,attrs,text)=>`<option${attrs} data-i18n="${esc(text)}">${t(text)}</option>`);
    const pieces=source.split(/(<[^>]*>)/g);
    let inOption=false;
    return pieces.map((part,index)=>{
      if(part.startsWith('<')){
        if(/^<option\b/i.test(part))inOption=true;
        if(/^<\/option\b/i.test(part))inOption=false;
        return part.replace(/(placeholder|title|aria-label)="([^"<>]*[\u3400-\u9fff][^"<>]*)"/g,
        (_,attr,value)=>`${attr}="${esc(t(value))}" data-i18n-${attr}="${esc(value)}"`);
      }
      // Options are already bound above. Wrapping their text in a span creates
      // invalid select markup, particularly when switching back to Chinese.
      if(inOption)return part;
      // A template chunk may begin inside an attribute. Bind only text known
      // to be outside a tag; translate the remaining static fragment normally.
      if(index===0&&/["'=]/.test(part.split('>')[0]))return t(part);
      if(/[\u3400-\u9fff]/.test(part))return `<span data-i18n="${esc(part)}">${t(part)}</span>`;
      return part;
    }).join('');
  }
  function dictionary(values){return new Proxy(values,{get:(obj,key)=>typeof obj[key]==='string'?t(obj[key]):obj[key]});}
  function apply(root=document){
    const elements=[];if(root.nodeType===1)elements.push(root);
    if(root.querySelectorAll)elements.push(...root.querySelectorAll('[data-i18n],[data-i18n-placeholder],[data-i18n-title],[data-i18n-aria-label]'));
    for(const el of elements){
      if(el.hasAttribute('data-i18n')){const text=t(el.getAttribute('data-i18n'));if(el.textContent!==text)el.textContent=text;}
      for(const attr of ['placeholder','title','aria-label'])if(el.hasAttribute('data-i18n-'+attr)){
        const text=t(el.getAttribute('data-i18n-'+attr));if(el.getAttribute(attr)!==text)el.setAttribute(attr,text);
      }
    }
    document.documentElement.lang=locale;
    for(const button of document.querySelectorAll('[data-locale]'))button.setAttribute('aria-pressed',String(button.dataset.locale===locale));
  }
  function setLocale(value){
    if(!supported.has(value)||value===locale)return;
    locale=value;try{localStorage.setItem(storageKey,value);}catch{}
    apply();window.dispatchEvent(new CustomEvent('biopack:locale',{detail:{locale}}));
  }
  document.addEventListener('click',event=>{const button=event.target.closest('[data-locale]');if(button)setLocale(button.dataset.locale);});
  // Only explicitly marked UI nodes are observed. No dictionary scan of data or logs.
  new MutationObserver(records=>{for(const r of records)for(const n of r.addedNodes)if(n.nodeType===1)apply(n);}).observe(document.documentElement,{childList:true,subtree:true});
  apply();
  return {t,markup,dictionary,apply,setLocale,get locale(){return locale;}};
})();

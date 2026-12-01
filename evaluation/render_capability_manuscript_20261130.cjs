/* Editable review manuscript from the terminal evidence-linked Markdown.
 * Uses docx-js; does not write or alter experimental results.
 * NODE_PATH should point to the desktop's bundled Node packages.
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const {Document, Packer, Paragraph, TextRun, HeadingLevel, Footer,
       AlignmentType, PageNumber, ExternalHyperlink, Table, TableRow, TableCell, WidthType} = require('docx');

function digest(file) { return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex'); }
function requireThat(condition, message) { if (!condition) throw new Error(message); }

// Read the small archived BibTeX collection, including nested title braces.
function bibliography(text) {
  const entries = new Map();
  for (const match of text.matchAll(/@\w+\{([^,]+),([\s\S]*?)(?=\n@\w+\{|$)/g)) {
    const fields = {}, body = match[2];
    for (const field of body.matchAll(/^\s*(\w+)\s*=\s*/gm)) {
      let i = field.index + field[0].length, start = i, value = '';
      if (body[i] === '{') {
        let level = 1; start = ++i;
        while (i < body.length && level) {
          if (body[i] === '{') level++;
          if (body[i] === '}') level--;
          if (level) i++;
        }
        requireThat(level === 0, 'Unclosed bibliography field'); value = body.slice(start, i);
      } else if (body[i] === '"') {
        start = ++i; while (i < body.length && body[i] !== '"') i++;
        value = body.slice(start, i);
      } else value = body.slice(i).split(/[\n,]/)[0];
      fields[field[1].toLowerCase()] = value.replace(/[{}]/g, '').replace(/\s+/g, ' ').trim();
    }
    requireThat(fields.title, 'Bibliography title missing: ' + match[1]);
    entries.set(match[1], fields);
  }
  return entries;
}

function authorText(author) {
  const people = (author || '').split(/\s+and\s+/).filter(Boolean);
  const formatted = people.slice(0, 6).map(person => {
    if (!person.includes(',')) return person;
    const [surname, rest] = person.split(/,\s*/, 2);
    const initials = rest.split(/[\s.-]+/).filter(Boolean).map(word => word[0]).join('');
    return surname + ' ' + initials;
  });
  if (people.length > 6) formatted.push('et al.');
  return formatted.join(', ');
}

async function main() {
  const directory = path.resolve(process.argv[2] || '');
  const stem = process.argv[3] || 'manuscript';
  requireThat(['manuscript','supplementary-methods','table1'].includes(stem), 'Unknown document');
  const report = JSON.parse(fs.readFileSync(path.join(directory, 'report.json'), 'utf8'));
  requireThat(report.status === 'assembled_evidence_linked_manuscript_draft', 'Terminal manuscript receipt required');
  const source = path.join(directory, stem + '.md');
  const bibPath = path.join(directory, 'references.bib');
  const text = fs.readFileSync(source, 'utf8'), entries = bibliography(fs.readFileSync(bibPath, 'utf8'));
  const numbers = new Map();
  const rendered = text.replace(/\[@[^\]]+\]/g, group => {
    const keys = [...group.matchAll(/@([A-Za-z0-9_]+)/g)].map(match => match[1]);
    return '[' + keys.map(key => {
      requireThat(entries.has(key), 'Missing reference: ' + key);
      if (!numbers.has(key)) numbers.set(key, numbers.size + 1);
      return numbers.get(key);
    }).join(', ') + ']';
  });
  requireThat(!rendered.includes('[@'), 'Unresolved citations');
  const children = [];
  for (const block of rendered.trim().split(/\n\s*\n/)) {
    if (block.trim().startsWith('|')) {
      const rows = block.trim().split('\n').filter(line => !/^\|[-:| ]+\|$/.test(line.trim()));
      requireThat(rows.length === 15 && rows.every(line => line.split('|').length === 6), 'Expected 14 methods and four columns');
      const widths=[1500,1600,1800,4738];
      children.push(new Table({width:{size:9638,type:WidthType.DXA},columnWidths:widths,
        rows:rows.map((line,index) => new TableRow({tableHeader:index===0,cantSplit:true,
          children:line.split('|').slice(1,-1).map((cell,column) => new TableCell({width:{size:widths[column],type:WidthType.DXA},
            children:[new Paragraph({children:[new TextRun({text:cell.trim(),bold:index===0,size:19})],spacing:{after:80,before:80}})]}))}))}));
      continue;
    }
    const line = block.replace(/\n/g, ' ').trim();
    const heading = line.match(/^(#{1,3})\s+(.*)$/);
    if (heading) children.push(new Paragraph({
      text: heading[2],
      heading: heading[1].length === 1 ? HeadingLevel.TITLE : heading[1].length === 2 ? HeadingLevel.HEADING_1 : HeadingLevel.HEADING_2,
      keepNext: true,
    }));
    else children.push(new Paragraph({children:[new TextRun(line)], widowControl:true}));
  }
  if (numbers.size) children.push(new Paragraph({text:'References', heading:HeadingLevel.HEADING_1, keepNext:true}));
  const citationMap = [];
  for (const [key, number] of numbers) {
    const item = entries.get(key);
    const authors = authorText(item.author);
    const sourceName = item.journal || item.booktitle || item.publisher || '';
    const volume = item.volume ? ';' + item.volume + (item.number ? '('+item.number+')' : '') : '';
    const pages = item.pages ? ':' + item.pages.replace(/--/g, '–') : '';
    const reference = `${number}. ${authors ? authors + '. ' : ''}${item.title}. ${sourceName ? sourceName + '. ' : ''}${item.year || ''}${volume}${pages}.`;
    const url = item.doi ? 'https://doi.org/' + item.doi : item.url;
    const runs = [new TextRun(reference)];
    if (url) runs.push(new TextRun(' '), new ExternalHyperlink({link:url,children:[new TextRun({text:url,style:'Hyperlink'})]}));
    children.push(new Paragraph({children:runs, widowControl:true, spacing:{after:120}}));
    citationMap.push({number,key,reference,url:url || null});
  }
  const document = new Document({
    creator:'BioPack study export', title:'BioPack: reusable containers for omics methods from papers and repositories',
    description:'Editable manuscript draft; author metadata and final journal formatting remain pending.',
    styles:{default:{document:{run:{font:'Arial',size:22},paragraph:{spacing:{after:100,line:276}}}},paragraphStyles:[
      {id:'Title',name:'Title',basedOn:'Normal',next:'Normal',run:{font:'Arial',size:32,bold:true,color:'000000'},paragraph:{spacing:{after:260}}},
      {id:'Heading1',name:'Heading 1',basedOn:'Normal',next:'Normal',quickFormat:true,run:{font:'Arial',size:26,bold:true,color:'000000'},paragraph:{outlineLevel:0,spacing:{before:220,after:120},keepNext:true}},
      {id:'Heading2',name:'Heading 2',basedOn:'Normal',next:'Normal',quickFormat:true,run:{font:'Arial',size:23,bold:true,color:'000000'},paragraph:{outlineLevel:1,spacing:{before:160,after:100},keepNext:true}},
    ]},
    sections:[{properties:{page:{size:{width:11906,height:16838},margin:{top:1134,right:1134,bottom:1134,left:1134}}},
      footers:{default:new Footer({children:[new Paragraph({alignment:AlignmentType.CENTER,children:[new TextRun({children:[PageNumber.CURRENT]})]})]})},children}],
  });
  const target = path.join(directory, stem + '.docx');
  requireThat(!fs.existsSync(target), 'Existing Word draft must be preserved');
  fs.writeFileSync(target, await Packer.toBuffer(document), {flag:'wx'});
  const prefix=stem==='manuscript'?'':stem+'-';
  fs.writeFileSync(path.join(directory,prefix+'citation-map.json'), JSON.stringify(citationMap,null,2)+'\n',{flag:'wx'});
  fs.writeFileSync(path.join(directory,prefix+'word-export.json'), JSON.stringify({
    status:'created_editable_word_draft_pending_structural_validation',source_sha256:digest(source),bibliography_sha256:digest(bibPath),
    word_sha256:digest(target),references:citationMap.length,layout:'A4, 20 mm margins, Arial 11 pt; review manuscript, not journal typesetting',
    visual_word_renderer:'not_run',script_sha256:digest(__filename),figures:'Separate source-data-linked PDF/SVG/PNG/TIFF figures; not rasterized into the text draft',
  },null,2)+'\n',{flag:'wx'});
  console.log(target);
}

if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
module.exports = {bibliography, authorText};

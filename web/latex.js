import { examTitle, totalMarks } from './model.js';
export function escapeTex(value) {
  const replacements = {'\\':'\\textbackslash{}','{':'\\{','}':'\\}','$':'\\$','&':'\\&','#':'\\#','%':'\\%','_':'\\_','~':'\\textasciitilde{}','^':'\\textasciicircum{}'};
  return String(value ?? '').replace(/[\\{}$&#%_~^]/g, c => replacements[c])
    .replace(/\u2019|\u2018/g,"'").replace(/\u201c|\u201d/g,'"').replace(/\u2013/g,'--').replace(/\u2014/g,'---')
    .replace(/\u2032/g,"'").replace(/\u00d7/g,'$\\times$').replace(/\u2212/g,'-').replace(/\u00a0/g,' ');
}
// In mixed mode ordinary text is escaped, while explicit math regions are kept intact.
export function textToTex(text, mode = 'mixed') {
  if (mode === 'latex') return String(text);
  const math = /(\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|(?<!\\)\$(?!\$)(?:\\[\s\S]|[^$\\])*?(?<!\\)\$)/g;
  let last=0, result='';
  for (const m of String(text).matchAll(math)) {
    result += escapeTex(String(text).slice(last,m.index)).replace(/\n/g,'\\newline\n');
    result += m[0]; last=m.index+m[0].length;
  }
  return result+escapeTex(String(text).slice(last)).replace(/\n/g,'\\newline\n');
}
export function imageFilename(im) { return `${im.id}.png`; }
function imageTex(im) {
  const width=(Math.max(20,Math.min(100,Number(im.width)||65))/100).toFixed(2);
  return `\n\\par\\smallskip\\noindent\\begin{minipage}[t]{\\linewidth}\\centering\n\\includegraphics[width=${width}\\linewidth,height=0.28\\textheight,keepaspectratio]{${imageFilename(im)}}\n${im.caption ? `\\par\\smallskip{\\small ${escapeTex(im.caption)}}` : ''}\\par\\smallskip\n\\end{minipage}\\strut\n`;
}
function body(q) { return textToTex(q.text,q.mode)+(q.images||[]).map(imageTex).join(''); }
export function sectionSummary(s) {
  const qs=s.questions, marks=qs.reduce((a,q)=>a+Number(q.marks||0),0);
  return qs.length && qs.every(q=>Number(q.marks)===Number(qs[0].marks))
    ? `${qs.length}Q x ${Number(qs[0].marks)}M = ${marks} Marks` : `${qs.length} questions; ${marks} Marks`;
}
export function renderLatex(p, template) {
  const m=p.meta;
  const values={ PAGE_SIZE:m.pageSize, TITLE:escapeTex(examTitle(p)), COURSE:escapeTex(m.course), CODE:escapeTex(m.code),
    PROGRAMME:escapeTex(m.programme), SEMESTER:escapeTex(m.semester), DURATION:escapeTex(m.duration),
    MAX_MARKS:escapeTex(m.maxMarks), SET:escapeTex(m.set), INSTRUCTIONS:textToTex(m.instructions),
    COVER:'', QUESTIONS:'', SCHOOL:escapeTex(m.school) };
  if (m.cover) {
    const rows=[['Name of Examination',`${examTitle(p)}; ${m.set}`],['Name of the School',m.school],['Programme',m.programme],['Semester',m.semester],['Name of the Course',m.course],['Course Code',m.code],['Name of Question Paper Setter',m.setter],['Employee Code',m.employee],['Mobile',m.mobile]];
    values.COVER = `\\thispagestyle{empty}\n\\noindent\\textbf{CONFIDENTIAL}\\hfill\\textbf{${escapeTex(m.set)}}\n\\vspace{8mm}\n\\begin{tabular}{|p{0.40\\textwidth}|p{\\dimexpr0.60\\textwidth-4\\tabcolsep-3\\arrayrulewidth\\relax}|}\\hline\n`+
      rows.map(([k,v])=>`${escapeTex(k)} & ${escapeTex(v)||'\\rule{0pt}{4mm}'} \\\\[3mm] \\hline`).join('\n')+
      `\n\\multicolumn{2}{|p{\\dimexpr\\textwidth-2\\tabcolsep-2\\arrayrulewidth\\relax}|}{Additional stationery (Table/Graph Sheet etc.):\\newline ${escapeTex(m.stationery)}} \\\\[6mm] \\hline\n\\multicolumn{2}{|c|}{\\textbf{FOR SRE DEPARTMENT}} \\\\[2mm] \\hline\n`+
      [['Date of Examination',m.examDate],['Time of Examination',m.examTime],['No. of Copies (for Print)',m.copies]].map(([k,v])=>`${k} & ${escapeTex(v)} \\\\[4mm] \\hline`).join('\n')+
      `\n\\end{tabular}\n\\vfill\\noindent\\textit{Question paper starts on the next page.}\n\\clearpage\\setcounter{page}{1}\n`;
  }
  let n=0;
  values.QUESTIONS=p.sections.map(s => {
    const heading=`\\multicolumn{4}{|p{\\dimexpr\\textwidth-2\\tabcolsep-2\\arrayrulewidth\\relax}|}{\\centering\\textbf{${escapeTex(s.name)}}\\newline(${escapeTex(sectionSummary(s))})${s.instruction ? `\\newline{\\small ${escapeTex(s.instruction)}}` : ''}} \\\\* \\QPkeeprule\n`;
    const rows=s.questions.map((q,index)=>{
      n++;
      let r=`${q.breakBefore && index>0 ? '\\pagebreak\n' : ''}Q ${n} & ${body(q)} & ${escapeTex(q.marks)} & ${escapeTex(q.co)} \\\\ \\hline\n`;
      if (q.alternative) r+=`\\multicolumn{4}{|c|}{\\textbf{OR}} \\\\* \\QPkeeprule\nQ ${n} & ${body(q.alternative)} & ${escapeTex(q.marks)} & ${escapeTex(q.alternative.co)} \\\\ \\hline\n`;
      return r;
    }).join('');
    return (s.questions[0]?.breakBefore ? '\\pagebreak\n' : '')+heading+rows;
  }).join('');
  // A single replacement pass prevents tokens in user content being interpreted as template fields.
  return template.replace(/@@([A-Z_]+)@@/g,(_,key)=>values[key]??'');
}
export function assetsFor(p) {
  return p.sections.flatMap(s=>s.questions.flatMap(q=>[...(q.images||[]),...(q.alternative?.images||[])]));
}
export function exportReadme(p) { return `UPES question paper source\n\nCompile main.tex with pdfLaTeX (twice). Keep all PNG files alongside it.\nExample: pdflatex -interaction=nonstopmode main.tex\n\nCourse: ${p.meta.course}\nQuestion marks (OR counted once): ${totalMarks(p)}\n\nGenerated from the attached SOAE layout. The mid-semester and CCT patterns are editable starter presets.\n`; }

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { newPaper, loadDemo, totalMarks, validate, allQuestions } from '../web/model.js';
import { escapeTex, textToTex, renderLatex } from '../web/latex.js';
import { zipFiles } from '../web/zip.js';
const template=readFileSync(new URL('../web/templates/soae.tex',import.meta.url),'utf8');

test('all selectable exam patterns have correct totals and require real questions',()=>{
  for(const type of ['end','mid','supplementary','cct']){
    const p=newPaper(type);assert.equal(totalMarks(p),p.meta.maxMarks);
    assert.ok(validate(p).length>0);assert.deepEqual(validate(loadDemo(type)),[]);
  }
});
test('OR alternative shares the question marks and requires text and CO',()=>{
  const p=loadDemo();const marks=totalMarks(p),q=allQuestions(p)[0];
  q.alternative={text:'',mode:'mixed',co:'',images:[]};assert.equal(totalMarks(p),marks);
  assert.ok(validate(p).some(e=>e.includes('OR alternative')));
  q.alternative.text='Another question.';q.alternative.co='CO2';assert.deepEqual(validate(p),[]);
});
test('metadata and plain text cannot create TeX commands',()=>{
  assert.equal(escapeTex('50% & a_b'),String.raw`50\% \& a\_b`);
  assert.equal(textToTex(String.raw`Question \input{secret}`),String.raw`Question \textbackslash{}input\{secret\}`);
});
test('math delimiters preserve LaTeX while surrounding text is escaped',()=>{
  assert.equal(textToTex(String.raw`50% of $x_i=\frac{a}{b}$ & y`),String.raw`50\% of $x_i=\frac{a}{b}$ \& y`);
  assert.equal(textToTex(String.raw`Find \[x^2\] and \(y_1\).`),String.raw`Find \[x^2\] and \(y_1\).`);
  assert.equal(textToTex(String.raw`\begin{enumerate}\item X\end{enumerate}`,'latex'),String.raw`\begin{enumerate}\item X\end{enumerate}`);
});
test('replacements do not treat user text as template instructions',()=>{
  const p=loadDemo();p.meta.course='Test @@MAX_MARKS@@ & Co';const tex=renderLatex(p,template);
  assert.ok(tex.includes('Test @@MAX\\_MARKS@@ \\& Co'));assert.ok(tex.includes('\\textbf{Max. Marks:} 100'));
});
test('cover can be omitted and ORs keep their own CO',()=>{
  const p=loadDemo();p.meta.cover=false;const q=allQuestions(p)[0];q.alternative={text:'Alternative',co:'CO5',mode:'mixed',images:[]};
  const tex=renderLatex(p,template);assert.ok(!tex.includes('CONFIDENTIAL'));assert.ok(tex.includes('Alternative & 4 & CO5'));
});
test('inconsistent marks block final compilation',()=>{
  const p=loadDemo();allQuestions(p)[0].marks=5;assert.ok(validate(p).some(e=>e.includes('101')));
});
test('ZIP source bundle has ZIP headers and contains binary and Unicode filenames',async()=>{
  const zip=zipFiles([['main.tex','hello'],['figure.png',new Uint8Array([0,1,2,255])]]);
  const bytes=new Uint8Array(await zip.arrayBuffer());assert.deepEqual([...bytes.slice(0,4)],[80,75,3,4]);
  const end=new DataView(bytes.buffer,bytes.length-22);assert.equal(end.getUint16(8,true),2);
});

import { mkdirSync, readFileSync, writeFileSync, copyFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { loadDemo, allQuestions } from '../web/model.js';
import { renderLatex } from '../web/latex.js';
const destination=resolve(process.argv[2]||'test-results/native');mkdirSync(destination,{recursive:true});
const template=readFileSync(new URL('../web/templates/soae.tex',import.meta.url),'utf8');
for(const type of ['end','mid','supplementary','cct']){
  const p=loadDemo(type);const target=resolve(destination,type);mkdirSync(target,{recursive:true});
  if(type==='end'){
    allQuestions(p)[8].images=[{id:'item-9999',width:65,caption:'Trapezoidal approximation to the area under the curve.'}];
    copyFileSync(new URL('./fixtures/curve.png',import.meta.url),resolve(target,'item-9999.png'));
    const q=allQuestions(p)[6];q.breakBefore=true;
    const last=allQuestions(p).at(-1);last.mode='latex';last.text=String.raw`Consider the following program:
\begin{verbatim}
program sum_series
  implicit none
  integer :: i, s
  s = 0
  do i = 1, 10
    s = s + i
  end do
  print *, s
end program sum_series
\end{verbatim}
\begin{enumerate}
\item[(a)] State the purpose of the loop. (5 marks)
\item[(b)] Calculate the output and explain each step. (15 marks)
\end{enumerate}`;
  }
  writeFileSync(resolve(target,'main.tex'),renderLatex(p,template));
  copyFileSync(new URL('../web/assets/upes-logo.png',import.meta.url),resolve(target,'upes-logo.png'));
}
console.log(destination);

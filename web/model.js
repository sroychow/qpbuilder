export const PRESETS = {
  end: { label: 'End semester', title: 'End Semester Examination', marks: 100, duration: '03 hrs.', sections: [[5,4],[4,10],[2,20]] },
  mid: { label: 'Mid semester', title: 'Mid Semester Examination', marks: 50, duration: '02 hrs.', sections: [[5,2],[4,5],[2,10]] },
  supplementary: { label: 'Supplementary', title: 'Supplementary Examination', marks: 100, duration: '03 hrs.', sections: [[5,4],[4,10],[2,20]] },
  cct: { label: 'CCT', title: 'Continuous Class Test', marks: 25, duration: '01 hr.', sections: [[5,5]] }
};
let serial = 0;
export function uid() { return `item-${++serial}`; }
export function question(marks = 4) {
  return { id: uid(), text: '', mode: 'mixed', marks, co: 'CO1', images: [], alternative: null, breakBefore: false };
}
export function newPaper(type = 'end') {
  const p = PRESETS[type];
  return {
    type, meta: { school: 'SOAE', course: '', code: '', programme: '', semester: '',
      term: 'Odd Semester', month: 'December', year: '2026', duration: p.duration,
      maxMarks: p.marks, set: 'Set 1', pageSize: 'letterpaper',
      instructions: 'Attempt all questions.\nAll symbols have their usual meanings unless stated otherwise.',
      cover: true, setter: '', employee: '', mobile: '', stationery: 'NOT APPLICABLE',
      examDate: '', examTime: '', copies: '' },
    sections: p.sections.map(([count, marks], i) => ({ id: uid(), name: `SECTION ${String.fromCharCode(65+i)}`,
      instruction: 'Attempt all questions.', questions: Array.from({ length: count }, () => question(marks)) }))
  };
}
export function allQuestions(p) { return p.sections.flatMap(s => s.questions); }
export function totalMarks(p) { return allQuestions(p).reduce((a,q) => a + Number(q.marks || 0), 0); }
export function filledCount(p) { return allQuestions(p).filter(q => q.text.trim()).length; }
export function examTitle(p) { return `${PRESETS[p.type].title} (${p.meta.term}), ${p.meta.month} ${p.meta.year}`; }
export function validate(p) {
  const errors = [];
  for (const [key, label] of [['course','Course name'],['code','Course code'],['programme','Programme'],['semester','Semester']]) {
    if (!p.meta[key].trim()) errors.push(`${label} is required.`);
  }
  if (!(Number(p.meta.maxMarks) > 0)) errors.push('Maximum marks must be positive.');
  if (Math.abs(totalMarks(p)-Number(p.meta.maxMarks)) > 0.001) errors.push(`Question marks total ${totalMarks(p)}; maximum marks is ${p.meta.maxMarks}.`);
  let n = 0;
  if (!p.sections.length) errors.push('Add at least one section.');
  for (const s of p.sections) {
    if (!s.name.trim()) errors.push('Every section needs a name.');
    if (!s.questions.length) errors.push(`${s.name} needs at least one question.`);
    for (const q of s.questions) {
      n++;
      if (!q.text.trim()) errors.push(`Q${n}: enter the question.`);
      if (!(Number(q.marks) > 0)) errors.push(`Q${n}: marks must be positive.`);
      if (!q.co.trim()) errors.push(`Q${n}: enter a CO.`);
      if (q.alternative && !q.alternative.text.trim()) errors.push(`Q${n}: enter the OR alternative or remove it.`);
      if (q.alternative && !q.alternative.co.trim()) errors.push(`Q${n}: enter a CO for the OR alternative.`);
    }
  }
  return errors;
}
export function loadDemo(type = 'end') {
  const p = newPaper(type);
  Object.assign(p.meta, {course:'Computational Physics',code:'PHYS3029',programme:'B.Sc. Physics',semester:'V'});
  const texts = [
    'Define absolute and relative errors. A measurement gives $x=3.14$ for a true value of $\\pi=3.14159$. Calculate both errors.',
    'State the intermediate value theorem and explain its role in the bisection method.',
    'Write the forward-difference formula for $f^{\\prime}(x)$ and state its order of error.',
    'Explain the purpose of a DO loop in Fortran. Give one example.',
    'Distinguish between interpolation and extrapolation, with one example of each.',
    'Use the bisection method to find a root of $f(x)=x^3-x-2$ in $[1,2]$. Show the first three iterations.',
    'Apply Euler\u2019s method to $dy/dx=x+y$, with $y(0)=1$ and $h=0.1$. Show two steps and compare with $y(x)=2e^x-x-1$.',
    'Write a Fortran program using loops to calculate the factorial of a positive integer. Do not use functions or subroutines.',
    'Explain the trapezoidal rule. Estimate $\\int_0^1 x^2\\,dx$ using four equal intervals and calculate the absolute error.',
    'Derive the central-difference formula for the first derivative using Taylor expansions. Apply it to $f(x)=\\sin x$ at $x=\\pi/4$ with $h=0.1$ and discuss the effect of step size.',
    'Describe the least-squares method for fitting a straight line $y=mx+c$. Derive the normal equations and explain how to interpret the residuals.'
  ];
  allQuestions(p).forEach((q,i) => { q.text = texts[i%texts.length]; q.co = `CO${Math.min(5,1+Math.floor(i/2))}`; });
  if (allQuestions(p)[9]) allQuestions(p)[9].alternative = { text: 'Explain Simpson\u2019s one-third rule. Derive the formula and apply it to $\\int_0^2 (1+x^2)\\,dx$ with four equal intervals.', mode:'mixed',co:'CO4',images:[] };
  return p;
}

// Ainstein API Client for FastAPI Backend
const API_BASE = '';

export const AVAILABLE_CHAPTERS = [
  {
    id: 'proportional-reasoning',
    title: 'Proportional Reasoning',
    grade: 8,
    description: 'Grade 8 · 14 problems',
    problems: [
      { id: 'g08-hegp107-ex001', title: 'Proportional Ratios: 3:4 and 72:96', uuid: 'g08-hegp107-ex001' },
      { id: 'g08-hegp107-ex002-lemonade', title: 'Lemonade Stand Sugar Ratios', uuid: 'g08-hegp107-ex002' },
      { id: 'g08-hegp107-ex002-ratio', title: 'Proportional Ratios: 6:8 and 72:96', uuid: 'g08-hegp107-ex002-ratio' },
      { id: 'g08-hegp107-ex003', title: 'Compound Wall Strength', uuid: 'g08-hegp107-ex003' },
      { id: 'g08-hegp107-ex004', title: 'Teacher-to-Student Ratio Comparison', uuid: 'g08-hegp107-ex004' },
      { id: 'g08-hegp107-ex005', title: 'Blackboard Width-Height Ratio', uuid: 'g08-hegp107-ex005' },
      { id: 'g08-hegp107-ex006', title: 'Age Ratios: Neelima and Her Mother', uuid: 'g08-hegp107-ex006' },
      { id: 'g08-hegp107-ex007', title: 'Ratio Fill-ins: 14:21', uuid: 'g08-hegp107-ex007' },
      { id: 'g08-hegp107-ex008', title: 'Rice for 80 Students', uuid: 'g08-hegp107-ex008' },
      { id: 'g08-hegp107-ex009', title: 'Car Travels 90 km in 150 minutes', uuid: 'g08-hegp107-ex009' },
      { id: 'g08-hegp107-ex010', title: 'Tea Cost Comparison: Himachal vs Meghalaya', uuid: 'g08-hegp107-ex010' },
      { id: 'g08-hegp107-ex011', title: 'Profit Sharing: Prashanti and Bhuvan', uuid: 'g08-hegp107-ex011' },
      { id: 'g08-hegp107-ex012', title: 'Sand and Cement Ratio Adjustment', uuid: 'g08-hegp107-ex012' },
      { id: 'g08-hegp107-p176-q1', title: 'Figure it Out p.176 Q1', uuid: 'g08-hegp107-p176-q1' },
      { id: 'g08-hegp107-p176-q2', title: 'Figure it Out p.176 Q2', uuid: 'g08-hegp107-p176-q2' },
      { id: 'g08-hegp107-p176-q3', title: 'Figure it Out p.176 Q3', uuid: 'g08-hegp107-p176-q3' }
    ]
  },
  {
    id: 'squares-and-cubes',
    title: 'Squares and Cubes',
    grade: 8,
    description: 'Grade 8 · 3 problems',
    problems: [
      { id: 'g08-hegp101-sqrt-324', title: 'Square Root of 324', uuid: 'g08-hegp101-sqrt-324' },
      { id: 'g08-hegp101-cbrt-3375', title: 'Cube Root of 3375', uuid: 'g08-hegp101-cbrt-3375' },
      { id: 'g08-hegp101-ex-p10-q6', title: 'Smallest Number for Perfect Square', uuid: 'g08-hegp101-ex-p10-q6' }
    ]
  },
  {
    id: 'power-play',
    title: 'Power Play',
    grade: 8,
    description: 'Grade 8 · 3 problems',
    problems: [
      { id: 'g08-hegp102-ex-p11-q1', title: 'Simplify 2⁻⁴ × 2⁷', uuid: 'g08-hegp102-ex-p11-q1' },
      { id: 'g08-hegp102-ex-p26-q5v', title: 'Simplify m⁵n¹²/(mn)⁹', uuid: 'g08-hegp102-ex-p26-q5v' },
      { id: 'g08-hegp102-ex-p26-q1', title: 'Units Digit of 2²²⁴ ÷ 4³²', uuid: 'g08-hegp102-ex-p26-q1' }
    ]
  },
  {
    id: 'inverse-proportion',
    title: 'Inverse Proportion',
    grade: 8,
    description: 'Grade 8 · 3 problems',
    problems: [
      { id: 'g08-hegp203-ex003', title: 'Workers and Road Laying', uuid: 'g08-hegp203-ex003' },
      { id: 'g08-hegp203-ex005', title: 'School Provisions Problem', uuid: 'g08-hegp203-ex005' },
      { id: 'g08-hegp203-ex006', title: 'Ram and Shyam Working Together', uuid: 'g08-hegp203-ex006' }
    ]
  },
  {
    id: 'percentages',
    title: 'Percentages',
    grade: 8,
    description: 'Grade 8 · 3 problems',
    problems: [
      { id: 'g08-hegp201-ex-p19-q1', title: 'Geometry Box Profit and Loss', uuid: 'g08-hegp201-ex-p19-q1' },
      { id: 'g08-hegp201-ex010', title: 'TV Depreciation Problem', uuid: 'g08-hegp201-ex010' },
      { id: 'g08-hegp201-ex-p22-q1', title: 'Simple vs Compound Interest', uuid: 'g08-hegp201-ex-p22-q1' }
    ]
  },
  {
    id: 'algebra-play',
    title: 'Algebra Play',
    grade: 8,
    description: 'Grade 8 · 22 problems',
    problems: [
      { id: 'g08-hegp206-grid-eq', title: 'Calendar Magic: 2 × 2 Block Adding to 36', uuid: 'g08-hegp206-grid-eq' },
      { id: 'g08-hegp206-age-q7', title: 'Mother and Daughter Age Problem', uuid: 'g08-hegp206-age-q7' },
      { id: 'g08-hegp206-heads-legs', title: 'Horses and Hens Problem', uuid: 'g08-hegp206-heads-legs' },
      { id: 'g08-hegp206-cyclic-37-q3', title: 'Cycling Digits: Sum Divisible by 37', uuid: 'g08-hegp206-cyclic-37-q3' },
      { id: 'g08-hegp206-abcabc-q4', title: 'abcabc Divided by 7, 11 and 13', uuid: 'g08-hegp206-abcabc-q4' },
      { id: 'g08-hegp206-think-number', title: 'Think of a Number: Always 2', uuid: 'g08-hegp206-think-number' },
      { id: 'g08-hegp206-date-trick', title: 'Date Trick: Find the Dates', uuid: 'g08-hegp206-date-trick' },
      { id: 'g08-hegp206-pyramid-3row', title: 'Number Pyramid: Top of 3 Rows', uuid: 'g08-hegp206-pyramid-3row' },
      { id: 'g08-hegp206-pyramid-4row', title: 'Number Pyramid: Top of 4 Rows', uuid: 'g08-hegp206-pyramid-4row' },
      { id: 'g08-hegp206-largest-137', title: 'Largest Product with 1, 3, 7', uuid: 'g08-hegp206-largest-137' },
      { id: 'g08-hegp206-largest-359', title: 'Largest Product with 3, 5, 9', uuid: 'g08-hegp206-largest-359' },
      { id: 'g08-hegp206-largest-proof', title: 'Largest Product: Prove qp × r', uuid: 'g08-hegp206-largest-proof' },
      { id: 'g08-hegp206-reverse-diff-q1', title: 'Reverse and Subtract: Divide by 9', uuid: 'g08-hegp206-reverse-diff-q1' },
      { id: 'g08-hegp206-reverse-sum-q2', title: 'Number Plus Its Reverse: Divisible by 11', uuid: 'g08-hegp206-reverse-sum-q2' },
      { id: 'g08-hegp206-shrines-q5', title: 'Three Shrines and Magical Ponds', uuid: 'g08-hegp206-shrines-q5' },
      { id: 'g08-hegp206-cows-q8', title: 'Gauri and Naina\'s Cows', uuid: 'g08-hegp206-cows-q8' },
      { id: 'g08-hegp206-dosa-price-q9', title: 'Dosa Cart (i): Selling Price', uuid: 'g08-hegp206-dosa-price-q9' },
      { id: 'g08-hegp206-dosa-count-q9', title: 'Dosa Cart (ii): How Many Dosas', uuid: 'g08-hegp206-dosa-count-q9' },
      { id: 'g08-hegp206-odd-fractions-q10', title: 'Fractions of Odd Numbers: Always 1/3', uuid: 'g08-hegp206-odd-fractions-q10' },
      { id: 'g08-hegp206-genie-start-q11', title: 'Karim and the Genie (i): Coins at the Start', uuid: 'g08-hegp206-genie-start-q11' },
      { id: 'g08-hegp206-genie-cost-q11', title: 'Karim and the Genie (ii): A Fair Cost', uuid: 'g08-hegp206-genie-cost-q11' },
      { id: 'g08-hegp206-genie-all-q11', title: 'Karim and the Genie (iii): Take All the Coins', uuid: 'g08-hegp206-genie-all-q11' },
      { id: 'g08-lin-ex003', title: 'Linear Equation: 3(x − 2) + 5 = 2x + 4', uuid: 'g08-lin-ex003' }
    ]
  },
  {
    id: 'real-numbers',
    title: 'Real Numbers',
    grade: 10,
    description: 'Grade 10 · 2 problems · SymPy',
    problems: [
      { id: 'g10-jemh101-ex-1-1-q1', title: 'Prime Factorisation of 140, 156, 3825, 5005 and 7429', uuid: 'g10-jemh101-ex-1-1-q1' },
      { id: 'g10-jemh101-ex-1-1-q2', title: 'LCM and HCF of Pairs: Verify LCM × HCF = Product', uuid: 'g10-jemh101-ex-1-1-q2' }
    ]
  },
  {
    id: 'polynomials',
    title: 'Polynomials',
    grade: 10,
    description: 'Grade 10 · 2 problems · SymPy',
    problems: [
      { id: 'g10-jemh102-ex-2-2-q1', title: 'Zeroes of Six Quadratics: Verify α + β = −b/a and αβ = c/a', uuid: 'g10-jemh102-ex-2-2-q1' },
      { id: 'g10-jemh102-ex-2-2-q2', title: 'Quadratic Polynomial from the Sum and Product of its Zeroes', uuid: 'g10-jemh102-ex-2-2-q2' }
    ]
  },
  {
    id: 'pair-of-linear-equations',
    title: 'Pair of Linear Equations',
    grade: 10,
    description: 'Grade 10 · 1 problem · Jev + SymPy',
    problems: [
      { id: 'g10-jemh103-ex-3-3-q2-ii', title: 'Ages of Nuri and Sonu: Form and Solve by Elimination', uuid: 'g10-jemh103-ex-3-3-q2-ii' }
    ]
  },
  {
    id: 'quadratic-equations',
    title: 'Quadratic Equations',
    grade: 10,
    description: 'Grade 10 · 1 problem · Jev + SymPy',
    problems: [
      { id: 'g10-quad-ex001', title: 'Quadratic Equation: x² - 5x + 6 = 0', uuid: 'g10-quad-ex001' }
    ]
  },
  {
    id: 'circles',
    title: 'Circles',
    grade: 10,
    description: 'Grade 10 · 2 problems · Jev + SymPy',
    problems: [
      { id: 'g10-jemh110-ex-10-2-q6', title: 'Tangent 4 cm from a Point 5 cm Away: Find the Radius', uuid: 'g10-jemh110-ex-10-2-q6' },
      { id: 'g10-jemh110-ex-10-2-q7', title: 'Concentric Circles 5 cm and 3 cm: Length of the Chord', uuid: 'g10-jemh110-ex-10-2-q7' }
    ]
  },
  {
    id: 'surface-areas-and-volumes',
    title: 'Surface Areas and Volumes',
    grade: 10,
    description: 'Grade 10 · 2 problems · Jev + SymPy',
    problems: [
      { id: 'g10-jemh112-ex-12-2-q1', title: 'Cone on a Hemisphere: Volume in Terms of π', uuid: 'g10-jemh112-ex-12-2-q1' },
      { id: 'g10-jemh112-ex-12-2-q6', title: 'Iron Pole: Two Cylinders, Find the Mass', uuid: 'g10-jemh112-ex-12-2-q6' }
    ]
  },
  {
    id: 'probability',
    title: 'Probability',
    grade: 10,
    description: 'Grade 10 · 3 problems · Jev + SymPy',
    problems: [
      { id: 'g10-jemh114-ex-14-1-q4', title: 'Which Cannot Be the Probability of an Event? (MCQ)', uuid: 'g10-jemh114-ex-14-1-q4' },
      { id: 'g10-jemh114-ex-14-1-q7', title: 'Same Birthday: P(not same) = 0.992, Find P(same)', uuid: 'g10-jemh114-ex-14-1-q7' },
      { id: 'g10-jemh114-ex-14-1-q10', title: 'Piggy Bank: P(50p Coin) and P(Not a ₹5 Coin)', uuid: 'g10-jemh114-ex-14-1-q10' }
    ]
  }
];

export async function fetchAllProblems() {
  const res = await fetch(`${API_BASE}/api/v1/problems`);
  if (!res.ok) throw new Error('Failed to fetch problems catalogue');
  return res.json();
}

export async function startTutorSession(problemId) {
  const res = await fetch(`${API_BASE}/api/v1/sessions/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ problem_id: problemId })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Could not start problem session');
  }
  return res.json();
}

export async function submitTutorStep(sessionId, studentInput) {
  const res = await fetch(`${API_BASE}/api/v1/sessions/${sessionId}/step`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ student_input: studentInput })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Step evaluation failed.');
  }
  return res.json();
}

export async function resetTutorSession(sessionId) {
  const res = await fetch(`${API_BASE}/api/v1/sessions/${sessionId}/reset`, {
    method: 'POST'
  });
  if (!res.ok) throw new Error('Failed to reset session');
  return res.json();
}

// Local Jev (which method?) + SymPy (is the maths correct?) over every line written so far
export async function classifyMethod(problemId, lines) {
  const res = await fetch(`${API_BASE}/api/v1/jev/classify`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ problem_id: problemId, lines })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Could not check this step. Please try again.');
  }
  return res.json();
}

export async function lockMethod(sessionId, methodId) {
  const res = await fetch(`${API_BASE}/api/v1/sessions/${sessionId}/method`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ method_id: methodId })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'The selected method is not available in this problem graph.');
  }
  return res.json();
}

export async function classifyJevMethod(problemId, studentWork) {
  const res = await fetch(`${API_BASE}/api/jev/method`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ problemId, studentWork })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.message || 'Jev could not classify this response.');
  }
  return res.json();
}

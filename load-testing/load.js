import { work, thresholds } from './common.js';
export const options = { stages: [{ duration: '1m', target: 10 }, { duration: '2m', target: 50 }, { duration: '3m', target: 100 }, { duration: '2m', target: 200 }, { duration: '1m', target: 0 }], thresholds };
export default work;
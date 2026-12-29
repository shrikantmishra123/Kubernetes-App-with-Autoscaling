import { work, thresholds } from './common.js';
export const options = { stages: [{ duration: '1m', target: 20 }, { duration: '2m', target: 100 }, { duration: '2m', target: 250 }, { duration: '1m', target: 0 }], thresholds };
export default work;
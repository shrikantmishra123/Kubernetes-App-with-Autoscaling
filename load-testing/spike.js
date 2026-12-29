import { work, thresholds } from './common.js';
export const options = { stages: [{ duration: '30s', target: 5 }, { duration: '10s', target: 200 }, { duration: '1m', target: 200 }, { duration: '10s', target: 5 }, { duration: '30s', target: 0 }], thresholds };
export default work;
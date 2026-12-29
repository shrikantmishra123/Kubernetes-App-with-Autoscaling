import http from 'k6/http';
import { check, sleep } from 'k6';
import { base, thresholds } from './common.js';
export const options = { vus: 1, duration: '10s', thresholds };
export default function () {
  const response = http.get(`${base}/health`);
  check(response, { 'healthy': (result) => result.status === 200 });
  sleep(1);
}
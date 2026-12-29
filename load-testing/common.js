import http from 'k6/http';
import { check, sleep } from 'k6';

export const base = (__ENV.BASE_URL || 'http://localhost:8000').replace(/\/$/, '');
export const iterations = Number(__ENV.WORK_ITERATIONS || 500000);
export const thresholds = { http_req_failed: ['rate<0.01'], http_req_duration: ['p(95)<500'] };
export function work() {
  const response = http.get(`${base}/api/work?iterations=${iterations}`, { timeout: '30s' });
  check(response, { 'work succeeded': (result) => result.status === 200 });
  sleep(0.1);
}
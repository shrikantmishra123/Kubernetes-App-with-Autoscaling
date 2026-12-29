import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter } from 'k6/metrics';
import { base } from './common.js';
const failed = new Counter('deployment_failed_requests');
export const options = { vus: 5, duration: __ENV.DURATION || '5m', thresholds: { http_req_failed: ['rate<0.01'], deployment_failed_requests: ['count==0'] } };
export default function () {
  const response = http.get(`${base}/api/version`, { timeout: '5s' });
  const ok = check(response, { 'version endpoint available': (result) => result.status === 200 });
  failed.add(ok ? 0 : 1);
  sleep(0.2);
}
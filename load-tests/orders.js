import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  stages: [
    { duration: '30s', target: 10 },
    { duration: '90s', target: 10 },
    { duration: '30s', target: 40 },
    { duration: '90s', target: 40 },
    { duration: '30s', target: 0 },
  ],
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<500'],
  },
};

const BASE = __ENV.BASE_URL || 'http://localhost:8088';

export default function () {
  const res = http.post(
    `${BASE}/orders`,
    JSON.stringify({ item: 'keyboard', quantity: 1, amount: 2499 }),
    { headers: { 'Content-Type': 'application/json' } },
  );
  check(res, { 'status is 201': (r) => r.status === 201 });
  sleep(0.5);
}

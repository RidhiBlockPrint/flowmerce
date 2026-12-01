// Run with: node --test tests/   (from the frontend folder; no packages needed)
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { clientAddress } from '../src/lib/clientIp.mjs';

const headers = (values) => new Headers(values);

test('Render (no CLIENT_IP_HEADER): the first X-Forwarded-For entry', () => {
  assert.equal(clientAddress(headers({ 'x-forwarded-for': '203.0.113.7, 10.0.0.1' }), {}), '203.0.113.7');
});

test('DigitalOcean: do-connecting-ip wins over X-Forwarded-For when CLIENT_IP_HEADER names it', () => {
  const h = headers({ 'do-connecting-ip': '198.51.100.4', 'x-forwarded-for': '10.244.0.9' });
  assert.equal(clientAddress(h, { CLIENT_IP_HEADER: 'do-connecting-ip' }), '198.51.100.4');
  assert.equal(clientAddress(h, { CLIENT_IP_HEADER: ' DO-Connecting-IP ' }), '198.51.100.4');
});

test('a visitor-sent do-connecting-ip is ignored unless the host is set to trust it', () => {
  const h = headers({ 'do-connecting-ip': '192.0.2.99', 'x-forwarded-for': '203.0.113.7' });
  assert.equal(clientAddress(h, {}), '203.0.113.7');
});

test('falls back to X-Forwarded-For when the named header is missing or empty', () => {
  assert.equal(clientAddress(headers({ 'x-forwarded-for': '203.0.113.7' }), { CLIENT_IP_HEADER: 'do-connecting-ip' }),
    '203.0.113.7');
  assert.equal(clientAddress(headers({ 'do-connecting-ip': ' ', 'x-forwarded-for': '203.0.113.8' }),
    { CLIENT_IP_HEADER: 'do-connecting-ip' }), '203.0.113.8');
});

test('unknown when no address header is there', () => {
  assert.equal(clientAddress(headers({}), {}), 'unknown');
  assert.equal(clientAddress(headers({}), { CLIENT_IP_HEADER: 'do-connecting-ip' }), 'unknown');
});

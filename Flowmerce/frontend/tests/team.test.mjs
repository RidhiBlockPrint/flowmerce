// Settings → Team screen rules (owner, 11 Dec 2026). Run with: node --test tests/   (from the frontend folder)
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { isOnlineTeam, levelsSummary, personChanges, signInAddress, startingAccess, teamWording } from '../src/lib/team.mjs';

const form = (person, extra = {}) => ({ name: person.name, access: startingAccess(person), allStores: true, storeIds: [], ...extra });
const NO_ROLE = { id: 'u1', name: 'Kiran', access: '', you: false };
const ADS = { id: 'u2', name: 'Meta', access: 'r-ads', you: false };

test('a person without a role keeps having none when only their name or stores change', () => {
    assert.equal(startingAccess(NO_ROLE), '');
    assert.deepEqual(personChanges(NO_ROLE, form(NO_ROLE, { name: ' Kiran S ' })), { name: 'Kiran S', stores: 'all' });
    assert.deepEqual(personChanges(NO_ROLE, form(NO_ROLE, { allStores: false, storeIds: ['s-cpc'] })), { name: 'Kiran', stores: ['s-cpc'] });
});

test('a role is sent only when the administrator picks a different one', () => {
    assert.equal('access' in personChanges(ADS, form(ADS)), false);
    assert.equal(personChanges(ADS, form(ADS, { access: 'admin' })).access, 'admin');
    assert.equal(personChanges(NO_ROLE, form(NO_ROLE, { access: 'r-ads' })).access, 'r-ads');
});

test('you never send your own role, and the owner starts on no role', () => {
    assert.equal('access' in personChanges({ ...ADS, you: true }, form(ADS, { access: 'admin' })), false);
    assert.equal(startingAccess({ access: 'owner' }), '');
    assert.equal(startingAccess(undefined), '');
});

test('levelsSummary lists Full then View only in section order, and Nothing when all are hidden', () => {
    const sections = [{ key: 'shipping', label: 'Shipping' }, { key: 'ads', label: 'Ads' }, { key: 'cro', label: 'CRO' }];
    assert.equal(levelsSummary({ ads: 'full', shipping: 'view', cro: 'hidden' }, sections), 'Full: Ads · View only: Shipping');
    assert.equal(levelsSummary({ cro: 'full', ads: 'full' }, sections), 'Full: Ads, CRO');
    assert.equal(levelsSummary({}, sections), 'Nothing');
});

test('the sign-in address keeps the app folder on the shared domain', () => {
    assert.equal(signInAddress('https://erp.example.test', '/flowmerce'), 'https://erp.example.test/flowmerce/login');
    assert.equal(signInAddress('http://127.0.0.1:3014', undefined), 'http://127.0.0.1:3014/login');
    assert.equal(signInAddress('http://127.0.0.1:3014', ''), 'http://127.0.0.1:3014/login');
});

test('the online Team page opens for both sign-ins, and the local list otherwise', () => {
  assert.equal(isOnlineTeam({ identity: 'supabase' }), true);
  assert.equal(isOnlineTeam({ identity: 'flowmerce' }), true);
  assert.equal(isOnlineTeam({ identity: 'local' }), false);
  assert.equal(isOnlineTeam(null), false);
});

test('with Flowmerce\'s own sign-in the Team page never sends people to Supabase', () => {
  const own = teamWording('flowmerce');
  for (const sentence of Object.values(own)) assert.doesNotMatch(sentence, /Supabase|ERP project/);
  assert.match(own.resetNote, /works straight away/);
  assert.match(own.handoverNote, /straight away/);
  assert.doesNotMatch(own.resetNote + own.handoverNote, /must|first sign in/);
});

test('with Supabase sign-in the Team page keeps today\'s sentences', () => {
  const supabase = teamWording('supabase');
  assert.equal(supabase.ownerCell, 'In Supabase');
  assert.match(supabase.resetNote, /shared by every app on the ERP project/);
  assert.deepEqual(teamWording(undefined), supabase);
});

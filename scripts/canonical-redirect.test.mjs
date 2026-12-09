import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import test from 'node:test';
import { legacyChannels, CUTOFF, DESTINATION } from './retire-preview-channels.mjs';

const script = readFileSync(new URL('../canonical-redirect.js', import.meta.url), 'utf8');
function redirect(href, source = script) {
  let destination;
  runInNewContext(source, { URL, window: { location: { href, replace: url => destination = url } } });
  return destination;
}

test('old home links land on the permanent home without loops', () => {
  for (const url of ['https://theeray.github.io/TAD-Lab-Manager', 'https://theeray.github.io/TAD-Lab-Manager/', 'https://tad-lab-manager.firebaseapp.com/', 'https://tad-lab-manager.web.app/', 'https://tadlabs.firebaseapp.com/']) {
    assert.equal(redirect(url), 'https://tadlabs.web.app/');
  }
  assert.equal(redirect('https://tadlabs.web.app/'), undefined);
});

test('estimator bookmarks and machine QR parameters survive', () => {
  for (const path of ['/projects/index.html', '/maintenance/index.html?machine=cnc-plasma-koike-01#report', '/machine.html?id=forming-formech-fm660', '/tutorials.html?q=metal%20cutting#results']) {
    assert.equal(redirect('https://theeray.github.io/TAD-Lab-Manager' + path), 'https://tadlabs.web.app' + path);
    for (const host of ['tad-lab-manager.web.app', 'tad-lab-manager.firebaseapp.com', 'tadlabs.firebaseapp.com']) {
      assert.equal(redirect('https://' + host + path), 'https://tadlabs.web.app' + path);
    }
    assert.equal(redirect('https://tadlabs.web.app' + path), undefined);
  }
});

test('unrelated apps, development hosts and Firebase auth remain untouched', () => {
  for (const url of ['https://theeray.github.io/tad-ai/', 'https://theeray.github.io/TAD-Lab-Manager-other/', 'http://localhost:5000/projects/index.html', 'https://tad-lab-manager--future-review-abc.web.app/', 'https://tad-lab-manager.firebaseapp.com/__/auth/action?mode=verifyEmail',
    'https://tad-lab-manager.web.app/__/auth/handler?mode=resetPassword',
    'https://tadlabs.firebaseapp.com/__/firebase/init.json', 'https://tadlabs--pr7-sample.web.app/']) {
    assert.equal(redirect(url), undefined);
  }
  assert.equal(new URL(redirect('https://theeray.github.io/TAD-Lab-Manager//evil.example/?next=https://evil.example')).origin, 'https://tadlabs.web.app');
});

test('all existing HTML entry points include the redirect before app code', () => {
  for (const page of ['index.html', 'machine.html', 'tutorials.html', 'equipment-checkout.html', 'projects/index.html', 'maintenance/index.html']) {
    const html = readFileSync(new URL('../' + page, import.meta.url), 'utf8');
    assert.match(html, /<head><script src="(?:\.\.\/)?canonical-redirect\.js"><\/script>/);
  }
  const fallback = readFileSync(new URL('../404.html', import.meta.url), 'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
  assert.equal(fallback.trim(), script.trim());
  assert.equal(redirect('https://theeray.github.io/TAD-Lab-Manager/old/unknown.html?x=1#part', fallback), 'https://tadlabs.web.app/old/unknown.html?x=1#part');
});

test('preview retirement cannot target live or newly created review channels', () => {
  assert.equal(DESTINATION, 'https://tadlabs.web.app');
  const old = { name: 'sites/tad-lab-manager/channels/pr1-test', createTime: '2026-08-01T00:00:00Z' };
  const live = { ...old, name: 'sites/tad-lab-manager/channels/live' };
  const future = { ...old, name: 'sites/tad-lab-manager/channels/future', createTime: '2026-10-22T00:00:00Z' };
  assert.deepEqual(legacyChannels([old, live, future, {name:'unknown'}]), [old]);
  assert.ok(Date.parse(CUTOFF) > Date.parse(old.createTime));
});

test('temporary deployment credentials and maintenance scripts are not published', () => {
  const config = JSON.parse(readFileSync(new URL('../firebase.json', import.meta.url), 'utf8'));
  assert.deepEqual(config.hosting.map(h => h.site), ['tadlabs', 'tad-lab-manager']);
  for (const host of config.hosting) {
    assert.equal(host.public, '.');
    assert.ok(host.ignore.includes('**/gha-creds-*.json'));
    assert.ok(host.ignore.includes('scripts/**'));
    assert.equal(host.redirects, undefined, 'use browser redirects to keep query strings');
  }
});

test('only an explicit old estimator backup link bypasses forwarding', () => {
  const old = 'https://tad-lab-manager.web.app';
  assert.equal(redirect(old + '/projects/index.html?recover=1'), undefined);
  assert.equal(redirect(old + '/machine.html?recover=1'), 'https://tadlabs.web.app/machine.html?recover=1');
});

test('printed machine codes and Linktree reports use the permanent address for every machine', () => {
  const read = path => readFileSync(new URL('../' + path, import.meta.url), 'utf8');
  const app = read('app.js').replace(/init\(\);\s*$/, '');
  const machines = JSON.parse(read('data/machines.json'));
  const links = read('LINKTREE-MAINTENANCE-LINKS.csv').trim().split(/\r?\n/).slice(1);
  assert.equal(links.length, machines.length);
  const page = {};
  const context = {
    URLSearchParams, location: {href: 'https://tadlabs--pr7-sample.web.app/machine.html'},
    document: {querySelector: selector => selector === '#machinePage' ? page : null}
  };
  runInNewContext(app, context);
  for (const {id} of machines) {
    context.location.search = '?id=' + encodeURIComponent(id) + '&unused=preview';
    context.renderMachinePage();
    const qr = page.innerHTML.match(/<img src="([^"]+)" alt="QR code/);
    assert.ok(qr, id);
    assert.equal(new URL(qr[1]).searchParams.get('data'), 'https://tadlabs.web.app/machine.html?id=' + id);
    assert.ok(links.some(line => line.startsWith(id + ',') &&
      line.endsWith(',https://tadlabs.web.app/maintenance/index.html?machine=' + id + '#report')), id);
  }
});

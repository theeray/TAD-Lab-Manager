/* Keep old bookmarks and machine QR links on the permanent TAD site. */
(function () {
  'use strict';
  var current = new URL(window.location.href);
  var githubPrefix = '/TAD-Lab-Manager';
  var onGitHub = current.hostname === 'theeray.github.io' &&
    (current.pathname === githubPrefix || current.pathname.indexOf(githubPrefix + '/') === 0);
  var onFirebaseAlias = ['tad-lab-manager.web.app', 'tad-lab-manager.firebaseapp.com',
    'tadlabs.firebaseapp.com'].indexOf(current.hostname) !== -1;
  if (!onGitHub && !onFirebaseAlias) return;
  // Firebase's reserved authentication handlers must stay on their own origin.
  if (current.pathname.indexOf('/__/') === 0) return;
  // Saved estimates live in this browser on the original domain. Allow explicit backup access.
  if (current.hostname === 'tad-lab-manager.web.app' && current.pathname === '/projects/index.html' &&
      current.searchParams.get('recover') === '1') return;
  var target = new URL('https://tadlabs.web.app/');
  target.pathname = onGitHub ? (current.pathname.slice(githubPrefix.length) || '/') : current.pathname;
  target.search = current.search;
  target.hash = current.hash;
  window.location.replace(target.href);
}());

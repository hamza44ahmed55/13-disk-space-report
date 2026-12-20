/* The page's engine: the same walk as the Python package, on a tree that lives here.

   A folder's size is the sum of everything under it, so finding it means visiting all
   of it. This does that with its own stack instead of recursion, stops at a depth
   limit, refuses to open a folder it has already opened (which is what a link back to a
   parent would otherwise do forever), and keeps a folder it could not read out of the
   total while still saying it was there. */
'use strict';

const MAX_DEPTH = 64;

/* A folder or a file. `readable: false` stands for a folder the walk was refused. */
function dir(name, children) {
  return { name, kind: 'dir', children: children || [], readable: true };
}

function file(name, bytes) {
  return { name, kind: 'file', bytes };
}

/* An invented tree: a phone's storage after a year, which is exactly the situation
   where nobody can say which folder ate the space. */
function sampleTree() {
  return dir('الجهاز', [
    dir('Photos', [
      dir('2024', [file('IMG_0412.jpg', 3_400_000), file('IMG_0413.jpg', 3_100_000),
        file('IMG_0414.jpg', 2_900_000)]),
      dir('2025', [file('IMG_9001.jpg', 4_200_000), file('IMG_9002.jpg', 4_100_000),
        file('IMG_9003.jpg', 3_800_000), file('VID_9004.mp4', 84_000_000)]),
      file('screenshot.png', 900_000),
    ]),
    dir('WhatsApp', [
      dir('Media', [file('VID-20250101.mp4', 42_000_000), file('VID-20250214.mp4', 38_000_000),
        file('IMG-20250301.jpg', 1_200_000)]),
      dir('Voice notes', [file('PTT-20250101.opus', 620_000), file('PTT-20250102.opus', 480_000)]),
    ]),
    dir('Downloads', [
      file('receipt.pdf', 220_000), file('statement.pdf', 1_800_000),
      file('installer.apk', 96_000_000),
    ]),
    dir('Documents', [dir('Work', [file('report.docx', 640_000), file('sheet.xlsx', 310_000)])]),
    dir('Backups', [file('phone-2024-01.zip', 512_000_000)]),
    file('notes.txt', 12_000),
  ]);
}

/* Totals, computed with a stack: no call stack to exhaust, and the depth is a number
   the page can show rather than a fact nobody can see. */
function walk(root, maxDepth = MAX_DEPTH) {
  const seen = new Set();
  const errors = [];
  let dirs = 0;
  let files = 0;
  let deepest = 0;
  // Totals from an earlier walk are cleared first: a second walk at a different depth
  // must not inherit numbers that belong to the first one.
  const stack = [{ node: root, depth: 0 }];
  const finished = [];
  const clear = [{ node: root, depth: 0 }];
  const cleared = new Set();
  while (clear.length) {
    const { node } = clear.pop();
    if (cleared.has(node)) continue;
    cleared.add(node);
    delete node.totalBytes;
    delete node.ownBytes;
    for (const child of node.children) if (child.kind === 'dir') clear.push({ node: child, depth: 0 });
  }

  while (stack.length) {
    const { node, depth } = stack.pop();
    dirs += 1;
    deepest = Math.max(deepest, depth);
    if (!node.readable) {
      errors.push({ path: node.name, reason: 'could not be read' });
      node.stopped = 'could not be read';
      finished.push(node);
      continue;
    }
    if (seen.has(node)) {
      errors.push({ path: node.name, reason: 'already visited, so not entered again' });
      node.stopped = 'already visited';
      finished.push(node);
      continue;
    }
    seen.add(node);
    let own = 0;
    for (const child of node.children) {
      if (child.kind === 'file') {
        files += 1;
        own += child.bytes;
        continue;
      }
      if (depth + 1 > maxDepth) {
        node.stopped = 'depth limit';
        continue;
      }
      if (seen.has(child)) {
        errors.push({ path: child.name, reason: 'already visited, so not entered again' });
        continue;
      }
      stack.push({ node: child, depth: depth + 1 });
    }
    node.ownBytes = own;
    finished.push(node);
  }

  for (const node of finished.reverse()) {
    if (node.kind !== 'dir') continue;
    node.totalBytes = (node.ownBytes || 0) +
      node.children.filter((child) => child.kind === 'dir' && child.totalBytes !== undefined)
        .reduce((sum, child) => sum + child.totalBytes, 0);
  }
  return { root, dirs, files, deepest, errors, total: root.totalBytes || 0 };
}

/* Every folder under the root, biggest first. */
function biggest(root, count = 6) {
  const folders = [];
  const seen = new Set();
  const stack = [...root.children];
  while (stack.length) {
    const node = stack.pop();
    if (node.kind !== 'dir' || node.totalBytes === undefined) continue;
    if (seen.has(node)) continue;          // a cycle in the children must not loop here
    seen.add(node);
    folders.push(node);
    stack.push(...node.children);
  }
  folders.sort((left, right) => right.totalBytes - left.totalBytes);
  return folders.slice(0, count);
}

function human(bytes) {
  const units = ['B', 'KB', 'MB', 'GB'];
  let value = Number.isFinite(bytes) ? bytes : 0;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return (unit === 0 ? String(Math.round(value)) : value.toFixed(1)) + ' ' + units[unit];
}

const spaceEngine = { dir, file, sampleTree, walk, biggest, human, MAX_DEPTH };

if (typeof module !== 'undefined' && module.exports) module.exports = spaceEngine;

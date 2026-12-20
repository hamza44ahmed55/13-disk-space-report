/* The page's engine on trees built here, so the walk is checked rather than assumed.
   Run with: node tests/test_space_js.js */
'use strict';

const assert = require('assert');
const path = require('path');

const engine = require(path.join(__dirname, '..', 'docs', 'space.js'));

let checks = 0;
function is(actual, want, message) {
  assert.deepStrictEqual(actual, want, message);
  checks += 1;
}

function main() {
  const simple = engine.dir('root', [
    engine.file('a.bin', 100),
    engine.dir('sub', [engine.file('b.bin', 200), engine.dir('deep', [engine.file('c.bin', 300)])]),
  ]);
  const walked = engine.walk(simple);
  is(walked.total, 600, 'a folder is its files plus everything under it');
  is(walked.files, 3, 'three files');
  is(walked.dirs, 3, 'three folders');
  is(walked.deepest, 2, 'the deepest folder is two levels down');
  is(simple.children[1].totalBytes, 500, 'the middle folder totals its own file and the one below');
  is(simple.children[1].ownBytes, 200, 'and knows what is directly inside it');

  const empty = engine.walk(engine.dir('empty', []));
  is(empty.total, 0, 'an empty folder is zero');
  is(empty.dirs, 1, 'and is still one folder');

  /* The loop guard: a link back to a parent must not walk forever. */
  const looped = engine.dir('root', [engine.dir('a', [engine.file('x', 10)])]);
  looped.children[0].children.push(looped);
  const loopWalk = engine.walk(looped);
  is(loopWalk.total, 10, 'the loop does not count the same file twice');
  is(loopWalk.errors.length, 1, 'and it is reported once');
  is(loopWalk.errors[0].reason, 'already visited, so not entered again', 'with the reason');

  /* A folder that cannot be read is named and left out of the total. */
  const closed = engine.dir('root', [engine.dir('closed', [engine.file('s', 99)]), engine.file('ok', 5)]);
  closed.children[0].readable = false;
  const closedWalk = engine.walk(closed);
  is(closedWalk.total, 5, 'an unreadable folder is not counted');
  is(closedWalk.errors.length, 1, 'but it is not silent either');

  /* The depth limit stops the walk instead of running to the end. */
  let deep = engine.dir('d0', []);
  let cursor = deep;
  for (let level = 1; level < 80; level += 1) {
    const next = engine.dir('d' + level, []);
    cursor.children.push(next);
    cursor = next;
  }
  cursor.children.push(engine.file('leaf.bin', 7));
  const shallow = engine.walk(deep, 5);
  is(shallow.deepest, 5, 'the walk stops at the depth limit');
  is(shallow.total, 0, 'so nothing below it is counted');
  const full = engine.walk(deep, 200);
  is(full.total, 7, 'and with the limit raised the leaf is counted');
  is(full.deepest, 79, 'at its real depth');

  /* Biggest folders, in order, without repeating the root. */
  const tree = engine.sampleTree();
  const sample = engine.walk(tree);
  const top = engine.biggest(tree, 3);
  is(top.length, 3, 'three folders come back');
  is(top[0].totalBytes >= top[1].totalBytes && top[1].totalBytes >= top[2].totalBytes, true,
    'biggest first');
  is(top.every((node) => node !== tree), true, 'the root is not one of them');
  is(sample.total > 0, true, 'the sample tree has a size');

  /* A cycle must not loop biggest() either: it walks the children, not the walk. */
  const cyclic = engine.dir('root', [engine.dir('a', [engine.file('x', 5)])]);
  cyclic.children[0].children.push(cyclic);
  engine.walk(cyclic);
  const cycTop = engine.biggest(cyclic, 5);
  is(cycTop.length >= 1, true, 'biggest survives a cycle in the children');

  /* A second walk at a lower depth must not inherit the first walk's totals. */
  const reused = engine.dir('root', [engine.dir('a', [engine.dir('b', [engine.file('c', 9)])])]);
  is(engine.walk(reused).total, 9, 'the deep walk counts the leaf');
  is(engine.walk(reused, 1).total, 0, 'a shallow walk does not reuse the old totals');

  is(engine.human(512), '512 B', 'bytes read plainly');
  is(engine.human(undefined), '0 B', 'a missing size reads as zero, not NaN');
  is(engine.human(1536), '1.5 KB', 'and kilobytes with one decimal');

  console.log('browser engine: ' + checks + ' checks passed');
}

main();

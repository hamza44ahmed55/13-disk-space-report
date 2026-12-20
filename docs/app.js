/* The page: an invented phone storage, walked the same way the tool walks a disk.

   Nothing here touches a real disk: the tree is built in the browser from invented
   folder and file names. Click a folder to open it. */
(function () {
  'use strict';

  const TEXT = {
    ar: {
      title: 'القرص اتملى',
      lede: 'القرص اتملى ومفيش حاجة بتقول أنهي فولدر خد المساحة. الفولدر حجمه مش مخزّن في أي مكان: هو مجموع اللي جواه، يعني لازم تتمشى على كله.',
      lang: 'EN',
      treeHeading: 'الفولدرات',
      total: 'المجموع',
      folders: 'فولدر',
      files: 'ملف',
      deepest: 'أعمق مستوى',
      biggest: 'أكبر الفولدرات',
      guardsHeading: 'إيه اللي بيوقّف المشي',
      guardDepth: 'حد للعمق: بنقف عند مستوى معيّن بدل ما ننزل لحد ما الذاكرة تخلص.',
      guardLoop: 'لينك بيرجع لفولدر اتفتح قبل كده: بنفتكر الفولدر نفسه فبنقف عند تاني زيارة بدل ما نلف للأبد.',
      guardError: 'فولدر مش مقروء: بيتقال عليه وبيتساب بره المجموع، بدل ما يختفي في صمت.',
      hint: 'دوس على أي فولدر تفتحه.',
      foot: 'الفكرة: المشي على شجرة فولدرات هو تكرار على الأبناء، وأي تكرار محتاج حد يوقفه: عمق، أو فولدر اتزار قبل كده، أو فولدر مش مقروء.',
      own: 'ملفات هنا',
      inside: 'جوه الفولدرات',
      stopped: 'وقفنا هنا',
    },
    en: {
      title: 'Where the disk went',
      lede: 'The disk is full and nothing says which folder ate it. A folder has no stored size: it is the sum of everything under it, so finding it means walking all of it.',
      lang: 'ع',
      treeHeading: 'The folders',
      total: 'Total',
      folders: 'folders',
      files: 'files',
      deepest: 'deepest level',
      biggest: 'Biggest folders',
      guardsHeading: 'What stops the walk',
      guardDepth: 'A depth limit: the walk stops at a level instead of running until memory runs out.',
      guardLoop: 'A link back to a folder already opened: the walk remembers which folders it has entered, so the second visit stops instead of looping forever.',
      guardError: 'A folder that cannot be read: it is named and left out of the total instead of vanishing silently.',
      hint: 'Tap a folder to open it.',
      foot: 'The idea: walking a folder tree is recursion on the children, and every recursion needs something to stop it: a depth, a folder already visited, or a folder that cannot be read.',
      own: 'files here',
      inside: 'in the folders under it',
      stopped: 'stopped here',
    },
  };

  let lang = 'ar';
  let open = new Set();
  let focused = null;
  let tree = null;
  let result = null;

  const el = (id) => document.getElementById(id);
  const t = () => TEXT[lang];

  function setLang(next) {
    lang = next;
    if (tree) tree.name = lang === 'ar' ? 'الجهاز' : 'Phone';
    document.documentElement.lang = lang === 'ar' ? 'ar' : 'en';
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
    document.title = t().title;
    el('title').textContent = t().title;
    el('lede').textContent = t().lede;
    el('lang-button').textContent = t().lang;
    el('tree-heading').textContent = t().treeHeading;
    el('biggest-heading').textContent = t().biggest;
    el('guards-heading').textContent = t().guardsHeading;
    el('guard-depth').textContent = t().guardDepth;
    el('guard-loop').textContent = t().guardLoop;
    el('guard-error').textContent = t().guardError;
    el('hint').textContent = t().hint;
    el('foot').textContent = t().foot;
    el('lang-button').setAttribute('aria-label', lang === 'ar' ? 'English' : 'العربية');
    draw();
  }

  /* A bar with no padding characters: a trailing "/" or a padded run of blocks gets
     reordered by the bidi rules in an Arabic page, and a bar that reads backwards is
     worse than no bar. */
  function bar(part, whole) {
    const width = 10;
    if (!whole) return '';
    const filled = part ? Math.max(1, Math.round(width * part / whole)) : 0;
    return '█'.repeat(filled);
  }

  function row(node, level) {
    const line = document.createElement('div');
    line.className = 'row' + (node.kind === 'dir' ? ' folder' : '');
    line.style.paddingInlineStart = (level * 12) + 'px';

    const name = document.createElement('span');
    name.className = 'name';
    if (node.kind === 'dir') {
      const opened = open.has(node) && node.totalBytes !== undefined;
      line.setAttribute('aria-expanded', opened ? 'true' : 'false');
      name.textContent = (open.has(node) ? '▾ ' : '▸ ') + node.name;
      line.setAttribute('role', 'button');
      line.setAttribute('tabindex', '0');
      const toggle = () => {
        focused = node;
        if (open.has(node)) open.delete(node);
        else open.add(node);
        draw();
      };
      line.addEventListener('click', toggle);
      line.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          toggle();
        }
      });
    } else {
      name.textContent = node.name;
    }
    line.appendChild(name);

    const size = document.createElement('span');
    size.className = 'size';
    size.dir = 'ltr';
    size.textContent = spaceEngine.human(node.kind === 'dir' ? node.totalBytes : node.bytes);
    line.appendChild(size);

    const graph = document.createElement('span');
    graph.className = 'graph';
    graph.dir = 'ltr';
    graph.textContent = bar(node.kind === 'dir' ? node.totalBytes : node.bytes, result.total);
    line.appendChild(graph);

    el('tree').appendChild(line);
    if (node === focused) {
      // draw() replaces every row, so the row that had focus is given it back.
      el('tree').setAttribute('data-focus', node.name);
      requestAnimationFrame(() => line.focus());
    }
    if (node.kind === 'dir' && open.has(node) && node.totalBytes !== undefined) {
      for (const child of sorted(node)) row(child, level + 1);
    }
  }

  function sorted(node) {
    return [...node.children].sort((left, right) => {
      const leftSize = left.kind === 'dir' ? (left.totalBytes || 0) : left.bytes;
      const rightSize = right.kind === 'dir' ? (right.totalBytes || 0) : right.bytes;
      return rightSize - leftSize;
    });
  }

  function draw() {
    if (!tree) return;
    el('total').textContent = spaceEngine.human(result.total);
    el('counts').textContent = result.dirs + ' ' + t().folders + ' · ' + result.files + ' ' + t().files
      + ' · ' + t().deepest + ' ' + result.deepest;
    el('tree').textContent = '';
    row(tree, 0);

    el('biggest').textContent = '';
    spaceEngine.biggest(tree, 5).forEach((node, index) => {
      const line = document.createElement('div');
      line.className = 'big';
      const label = document.createElement('span');
      const rank = document.createElement('b');
      rank.className = 'rank';
      rank.dir = 'ltr';
      rank.textContent = String(index + 1);
      label.appendChild(rank);
      label.appendChild(document.createTextNode(' ' + node.name));
      const size = document.createElement('span');
      size.className = 'size';
      size.dir = 'ltr';
      const share = result.total > 0 ? Math.round(100 * node.totalBytes / result.total) : 0;
      size.textContent = spaceEngine.human(node.totalBytes) + '  ' + share + '%';
      line.appendChild(label);
      line.appendChild(size);
      el('biggest').appendChild(line);
    });
  }

  el('lang-button').addEventListener('click', () => setLang(lang === 'ar' ? 'en' : 'ar'));

  tree = spaceEngine.sampleTree();
  result = spaceEngine.walk(tree);
  open.add(tree);
  open.add(tree.children.find((child) => child.name === 'Photos'));
  setLang('ar');
}());

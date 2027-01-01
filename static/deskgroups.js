/* Saved groups of maps on the furcaster desk (2027-01-01).

   "Saved" opens a list: a name opens its group, "Save" keeps the maps on show
   under a name. The groups stay in this browser; its tabs and windows share them.

   FW_DESKGROUPS.button(host, { suggest, take, open })
     suggest()     a name for the maps on show
     take()        the maps on show, as something JSON can hold
     open(group)   show it: what take() gave
   ES2018. */
window.FW_DESKGROUPS = (function () {
  'use strict';

  const KEY = 'fw.desk.groups';
  const MOST = 12;

  function read() {
    try {
      const saved = JSON.parse(localStorage.getItem(KEY) || '[]');
      return saved.filter((g) => g && g.name && g.group && Array.isArray(g.group.tabs) && g.group.tabs.length);
    } catch (e) {
      return []; // private mode, or not ours
    }
  }

  function write(groups) {
    try {
      localStorage.setItem(KEY, JSON.stringify(groups));
      return true;
    } catch (e) {
      return false;
    }
  }

  function make(tag, cls, text) {
    const node = document.createElement(tag);
    if (tag === 'button') node.type = 'button';
    node.className = cls;
    node.textContent = text;
    return node;
  }

  function button(host, maps) {
    const box = make('details', 'dm-saved', '');
    const opener = make('summary', '', 'Saved');
    const list = make('ul', '', '');
    const form = make('form', '', '');
    const name = make('input', 'dk-input', '');
    name.maxLength = 60;
    name.required = true;
    name.setAttribute('aria-label', 'Name of the group');
    const note = make('p', 'dm-saved-note', '');
    form.append(name, make('button', 'press is-small', 'Save'));
    form.lastChild.type = 'submit';
    const panel = make('div', 'dm-saved-panel', '');
    panel.append(list, form, note);
    box.append(opener, panel);
    host.append(box);

    function show() {
      const groups = read();
      list.replaceChildren(...groups.map((g) => {
        const row = make('li', '', '');
        const open = make('button', 'dm-saved-open', g.name);
        open.addEventListener('click', () => {
          box.open = false;
          maps.open(g.group);
        });
        const remove = make('button', 'dm-x', '\u00d7');
        remove.title = `Delete ${g.name}`;
        remove.setAttribute('aria-label', remove.title);
        remove.addEventListener('click', (event) => {
          event.stopPropagation(); // the row goes, the list stays open
          write(read().filter((other) => other.name !== g.name));
          show();
          name.focus();
        });
        row.append(open, remove);
        return row;
      }));
      list.hidden = !groups.length;
    }

    form.addEventListener('submit', (event) => {
      event.preventDefault();
      const title = name.value.trim();
      if (!title) return;
      // The same name again replaces that group, in its place.
      const groups = read();
      const at = groups.findIndex((g) => g.name === title);
      if (at < 0 && groups.length >= MOST) {
        note.textContent = `${MOST} groups are the most. Delete one first.`;
        return;
      }
      groups.splice(at < 0 ? groups.length : at, 1, { name: title, group: maps.take() });
      note.textContent = write(groups) ? 'Saved in this browser.' : 'This browser does not keep it.';
      show();
    });
    box.addEventListener('toggle', () => {
      if (!box.open) return;
      name.value = maps.suggest();
      note.textContent = '';
      show();
    });
    document.addEventListener('click', (event) => {
      if (box.open && !box.contains(event.target)) box.open = false;
    });
    box.addEventListener('keydown', (event) => {
      if (event.key !== 'Escape') return;
      event.stopPropagation(); // not the full screen's
      box.open = false;
      opener.focus();
    });
  }

  return { button };
})();

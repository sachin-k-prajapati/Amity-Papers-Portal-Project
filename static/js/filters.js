document.addEventListener('DOMContentLoaded', () => {
  const form = document.getElementById('paper-filters');
  if (!form) return;

  const institute = document.getElementById('institute-filter');
  const program = document.getElementById('program-filter');
  const semester = document.getElementById('semester-filter');
  const years = document.getElementById('year-options');
  const subjects = document.getElementById('subject-options');
  let requestVersion = 0;

  async function getJson(path, params) {
    const response = await fetch(`${path}?${new URLSearchParams(params)}`);
    if (!response.ok) throw new Error('Request failed');
    return response.json();
  }

  function resetSelect(select, label) {
    select.replaceChildren(new Option(label, ''));
    select.disabled = true;
  }

  function clearOptions() {
    years.textContent = 'Select a semester to see examination years.';
    subjects.textContent = 'Select a semester to see subjects.';
  }

  function renderCheckboxes(container, items, name, label) {
    container.replaceChildren();
    for (const item of items) {
      const row = document.createElement('label');
      row.className = `${name}-option flex items-center py-1 px-2 hover:bg-gray-100 rounded`;
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.name = name;
      box.value = name === 'year' ? item : item.id;
      box.className = 'mr-2 rounded text-blue-500';
      row.append(box, document.createTextNode(label(item)));
      container.append(row);
    }
    if (!items.length) container.textContent = 'No available options.';
  }

  institute.addEventListener('change', async () => {
    const version = ++requestVersion;
    resetSelect(program, 'All programs');
    resetSelect(semester, 'Select program first');
    clearOptions();
    if (!institute.value) return;
    try {
      const data = await getJson('/api/programs/', {institute: institute.value});
      if (version !== requestVersion) return;
      for (const entry of data) program.add(new Option(entry.name, entry.id));
      program.disabled = false;
    } catch {
      if (version === requestVersion) resetSelect(program, 'Could not load programs');
    }
  });

  program.addEventListener('change', async () => {
    const version = ++requestVersion;
    resetSelect(semester, 'All semesters');
    clearOptions();
    if (!program.value) return;
    try {
      const data = await getJson('/api/semesters/', {program: program.value});
      if (version !== requestVersion) return;
      for (const entry of data) semester.add(new Option(`Semester ${entry.number}`, entry.id));
      semester.disabled = false;
    } catch {
      if (version === requestVersion) resetSelect(semester, 'Could not load semesters');
    }
  });

  semester.addEventListener('change', async () => {
    const version = ++requestVersion;
    clearOptions();
    if (!semester.value) return;
    try {
      years.textContent = subjects.textContent = 'Loading…';
      const data = await getJson('/api/subjects/', {semester: semester.value});
      if (version !== requestVersion) return;
      renderCheckboxes(years, data.years, 'year', String);
      renderCheckboxes(subjects, data.subjects, 'subject', item => `${item.code} — ${item.name}`);
    } catch {
      if (version === requestVersion) years.textContent = subjects.textContent = 'Could not load filters. Try selecting again.';
    }
  });

  for (const [name, container] of [['year', years], ['subject', subjects]]) {
    document.getElementById(`${name}-search`).addEventListener('input', event => {
      const query = event.target.value.toLowerCase();
      for (const label of container.querySelectorAll('label')) {
        label.style.display = label.textContent.toLowerCase().includes(query) ? '' : 'none';
      }
    });
    document.getElementById(`toggle-${name}s`).addEventListener('click', () => {
      const boxes = [...container.querySelectorAll('input[type=checkbox]')];
      const select = boxes.some(box => !box.checked);
      boxes.forEach(box => { box.checked = select; });
    });
  }

  document.getElementById('sort-dropdown').addEventListener('change', () => form.requestSubmit());
});

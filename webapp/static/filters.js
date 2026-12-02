/* Клиентские фильтры сводок: поиск, уровень, группа.
   Ничего не отправляет на сервер — работает и на 300 строках, и на 129 столбцах. */
(function () {
  "use strict";

  function text(row, query) {
    return !query || (row.dataset.search || row.textContent).toLowerCase().includes(query);
  }

  function setCounter(id, shown, total) {
    var el = document.getElementById(id);
    if (el) el.textContent = "Показано " + shown + " из " + total;
  }

  function initScales() {
    var search = document.getElementById("scale-search");
    var level = document.getElementById("level-filter");
    if (!search || !level) return;
    var rows = document.querySelectorAll(".scales-table tbody tr[data-level]");
    var sections = document.querySelectorAll("[data-spectrum-section]");
    var links = document.querySelectorAll("[data-spectrum-link]");

    function apply() {
      var query = search.value.trim().toLowerCase();
      var wanted = level.value;
      var shown = 0;
      rows.forEach(function (row) {
        var ok = (!wanted || row.dataset.level === wanted) && text(row, query);
        row.hidden = !ok;
        if (ok) shown++;
      });
      sections.forEach(function (section) {
        section.hidden = !section.querySelector("tbody tr:not([hidden])");
      });
      links.forEach(function (link) {
        var target = document.getElementById(link.dataset.spectrumLink);
        link.hidden = !!(target && target.hidden);
      });
      setCounter("scale-counter", shown, rows.length);
    }
    search.addEventListener("input", apply);
    level.addEventListener("change", apply);
    apply();
  }

  function initMatrix() {
    var search = document.getElementById("matrix-search");
    var group = document.getElementById("matrix-group");
    var level = document.getElementById("matrix-level");
    if (!search || !group || !level) return;
    var rows = document.querySelectorAll(".matrix-table tbody tr[data-levels]");

    function apply() {
      var query = search.value.trim().toLowerCase();
      var wanted = level.value;
      var shown = 0;
      rows.forEach(function (row) {
        var levels = (row.dataset.levels || "").split(" ");
        var ok = (!group.value || row.dataset.group === group.value)
          && (!wanted || levels.indexOf(wanted) !== -1)
          && text(row, query);
        row.hidden = !ok;
        if (ok) shown++;
      });
      setCounter("matrix-counter", shown, rows.length);
    }
    search.addEventListener("input", apply);
    group.addEventListener("change", apply);
    level.addEventListener("change", apply);
    apply();
  }

  function initStudentList() {
    var search = document.getElementById("result-search");
    var group = document.getElementById("result-group");
    if (!search || !group) return;
    var rows = document.querySelectorAll("[data-student-rows] tr[data-group]");

    function apply() {
      var query = search.value.trim().toLowerCase();
      var shown = 0;
      rows.forEach(function (row) {
        var ok = (!group.value || row.dataset.group === group.value) && text(row, query);
        row.hidden = !ok;
        if (ok) shown++;
      });
      setCounter("result-counter", shown, rows.length);
    }
    search.addEventListener("input", apply);
    group.addEventListener("change", apply);
    apply();
  }

  document.addEventListener("DOMContentLoaded", function () {
    initScales();
    initMatrix();
    initStudentList();
  });
})();

/* Backup Scheduler — product website scripts */
(function () {
  "use strict";

  // Mobile navigation toggle
  var toggle = document.getElementById("nav-toggle");
  var links = document.getElementById("nav-links");

  if (toggle && links) {
    toggle.addEventListener("click", function () {
      var open = links.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.setAttribute("aria-label", open ? "Close menu" : "Open menu");
    });

    links.addEventListener("click", function (event) {
      if (event.target.closest("a")) {
        links.classList.remove("open");
        toggle.setAttribute("aria-expanded", "false");
        toggle.setAttribute("aria-label", "Open menu");
      }
    });

    document.addEventListener("click", function (event) {
      if (!links.contains(event.target) && !toggle.contains(event.target)) {
        links.classList.remove("open");
        toggle.setAttribute("aria-expanded", "false");
        toggle.setAttribute("aria-label", "Open menu");
      }
    });
  }

  // Footer year
  var year = document.getElementById("year");
  if (year) {
    year.textContent = String(new Date().getFullYear());
  }

  // Highlight the current page in the navigation
  var page = location.pathname.split("/").pop() || "index.html";
  document.querySelectorAll(".nav-links a[href]").forEach(function (link) {
    var href = link.getAttribute("href").split("#")[0];
    if (href === page && !link.classList.contains("btn")) {
      link.classList.add("active");
    }
  });

  // Licence request form -> mailto (no data leaves the page)
  var form = document.getElementById("licence-form");
  if (form) {
    form.addEventListener("submit", function (event) {
      event.preventDefault();

      var mid = form.machine_id.value.trim().toUpperCase();
      var edition = form.edition.value;
      var term = form.term.options[form.term.selectedIndex].text;
      var email = form.email.value.trim();

      if (!/^[0-9A-F]{4}(-?[0-9A-F]{4}){3}$/.test(mid)) {
        form.machine_id.focus();
        form.machine_id.setCustomValidity("Enter the Machine ID in the form XXXX-XXXX-XXXX-XXXX.");
        form.machine_id.reportValidity();
        return;
      }
      form.machine_id.setCustomValidity("");

      var subject = "Backup Scheduler licence request — " + edition;
      var body = [
        "Machine ID: " + mid,
        "Edition: " + edition,
        "Term: " + term,
        "Contact e-mail: " + email,
        "",
        "Please issue a signed licence key for this machine."
      ].join("\r\n");

      location.href = "mailto:sales@backupscheduler.in"
        + "?subject=" + encodeURIComponent(subject)
        + "&body=" + encodeURIComponent(body);
    });

    form.machine_id.addEventListener("input", function () {
      form.machine_id.setCustomValidity("");
    });
  }
})();

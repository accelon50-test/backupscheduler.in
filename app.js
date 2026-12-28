/* Backup Scheduler - product website scripts */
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

  // Licence request form -> server-side request.php (sales@ + support@).
  // No e-mail client is required. If the server cannot be reached or cannot
  // deliver the request, the visitor gets a one-click mailto fallback.
  var form = document.getElementById("licence-form");
  if (form) {
    var submitBtn = document.getElementById("licence-submit");
    var statusBox = document.getElementById("licence-status");
    var startedField = document.getElementById("form-started");
    var fallbackLink = null;

    if (startedField) {
      startedField.value = String(Date.now());
    }

    var fields = {
      machine_id: form.elements.machine_id,
      contact_name: form.elements.contact_name,
      phone: form.elements.phone,
      email: form.elements.email,
      notes: form.elements.notes
    };

    function clearStatus() {
      if (!statusBox) return;
      statusBox.hidden = true;
      statusBox.className = "form-status";
      statusBox.textContent = "";
      fallbackLink = null;
    }

    function showStatus(kind, message, fallbackHref) {
      if (!statusBox) return;
      statusBox.hidden = false;
      statusBox.className = "form-status " + kind;
      statusBox.textContent = "";
      var text = document.createElement("span");
      text.textContent = message;
      statusBox.appendChild(text);
      if (fallbackHref) {
        var wrap = document.createElement("span");
        wrap.className = "form-status-fallback";
        fallbackLink = document.createElement("a");
        fallbackLink.href = fallbackHref;
        fallbackLink.textContent = "Send this request with your e-mail app instead";
        wrap.appendChild(fallbackLink);
        statusBox.appendChild(wrap);
      }
    }

    function clearFieldErrors() {
      Object.keys(fields).forEach(function (name) {
        if (fields[name] && fields[name].setCustomValidity) {
          fields[name].setCustomValidity("");
        }
      });
    }

    function failField(name, message) {
      var input = fields[name];
      if (!input) {
        showStatus("err", message, null);
        return;
      }
      input.setCustomValidity(message);
      input.focus();
      input.reportValidity();
    }

    function buildMailto(mid, edition, term, fullName, phone, email, notes) {
      var subject = "Backup Scheduler licence request - " + edition;
      var lines = [
        "Machine ID: " + mid,
        "Edition: " + edition,
        "Term: " + term,
        "Name: " + fullName,
        "Phone: " + phone,
        "Contact e-mail: " + email
      ];
      if (notes) {
        lines.push("", "Notes:", notes);
      }
      lines.push("", "Please contact me about a signed licence key for this machine.");
      return "mailto:sales@backupscheduler.in,support@backupscheduler.in"
        + "?subject=" + encodeURIComponent(subject)
        + "&body=" + encodeURIComponent(lines.join("\r\n"));
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      clearFieldErrors();
      clearStatus();

      var mid = (fields.machine_id.value || "").trim().toUpperCase();
      var edition = form.edition.value;
      var term = form.term.options[form.term.selectedIndex].text;
      var fullName = (fields.contact_name.value || "").trim().replace(/\s+/g, " ");
      var phone = (fields.phone.value || "").trim();
      var email = (fields.email.value || "").trim();
      var notes = (fields.notes && fields.notes.value ? fields.notes.value : "").trim();

      if (!/^[0-9A-F]{4}(-?[0-9A-F]{4}){3}$/.test(mid)) {
        failField("machine_id", "Enter the Machine ID in the form XXXX-XXXX-XXXX-XXXX.");
        return;
      }
      fields.machine_id.value = mid.replace(/^([0-9A-F]{4})(?=[0-9A-F])/, "$1-")
        .replace(/^([0-9A-F]{4}-[0-9A-F]{4})(?=[0-9A-F])/, "$1-")
        .replace(/^([0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4})(?=[0-9A-F])/, "$1-");

      if (fullName.length < 2) {
        failField("contact_name", "Enter your name so our team knows who to contact.");
        return;
      }

      var digits = phone.replace(/\D/g, "");
      if (!/^[0-9+()\-.\s]+$/.test(phone) || digits.length < 7 || digits.length > 15) {
        failField("phone", "Enter a valid phone number with 7 to 15 digits.");
        return;
      }

      if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) {
        failField("email", "Enter a valid e-mail address, for example name@company.com.");
        return;
      }

      if (notes.length > 2000) {
        failField("notes", "Please keep notes under 2000 characters.");
        return;
      }

      if (!startedField || !startedField.value) {
        if (startedField) startedField.value = String(Date.now());
      }

      var data = new FormData(form);
      data.set("machine_id", mid);
      data.set("edition", edition);
      data.set("term", form.term.value);
      data.set("contact_name", fullName);
      data.set("phone", phone);
      data.set("email", email);
      data.set("notes", notes);

      var fallbackHref = buildMailto(mid, edition, term, fullName, phone, email, notes);
      var originalLabel = submitBtn ? submitBtn.textContent : "";
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent = "Sending request…";
      }

      fetch("request.php", {
        method: "POST",
        body: data,
        credentials: "same-origin",
        headers: { "Accept": "application/json" }
      }).then(function (response) {
        return response.text().then(function (text) {
          var payload = null;
          try {
            payload = JSON.parse(text);
          } catch (parseError) {
            payload = null;
          }
          return { response: response, payload: payload };
        });
      }).then(function (result) {
        var payload = result.payload;
        if (result.response.ok && payload && payload.ok) {
          showStatus("ok", payload.message || "Thank you - your licence request has been sent.", null);
          form.reset();
          if (startedField) startedField.value = String(Date.now());
          fields.machine_id.value = "";
          if (submitBtn) {
            submitBtn.textContent = "Send another request";
            submitBtn.disabled = false;
          }
          return;
        }

        if (payload && payload.errors) {
          var first = Object.keys(payload.errors)[0];
          if (first && fields[first]) {
            failField(first, payload.errors[first]);
            if (submitBtn) {
              submitBtn.textContent = originalLabel;
              submitBtn.disabled = false;
            }
            return;
          }
        }

        var message = (payload && payload.message)
          ? payload.message
          : "We could not send your request just now. Please try again, or e-mail sales@backupscheduler.in directly.";
        showStatus("err", message, (payload && payload.fallback) ? payload.fallback : fallbackHref);
        if (submitBtn) {
          submitBtn.textContent = originalLabel;
          submitBtn.disabled = false;
        }
      }).catch(function () {
        showStatus(
          "err",
          "We could not reach the request service. Check your internet connection and try again, or send the request with your e-mail app.",
          fallbackHref
        );
        if (submitBtn) {
          submitBtn.textContent = originalLabel;
          submitBtn.disabled = false;
        }
      });
    });

    ["machine_id", "contact_name", "phone", "email", "notes"].forEach(function (fieldName) {
      if (!form.elements[fieldName]) return;
      form.elements[fieldName].addEventListener("input", function () {
        form.elements[fieldName].setCustomValidity("");
      });
    });
  }
})();

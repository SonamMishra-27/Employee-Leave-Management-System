/* Shared helpers: CSRF header, AJAX wrapper, safe rendering, toasts, busy buttons, UI builders. */
(function ($) {
  "use strict";

  var csrfToken = $('meta[name="csrf-token"]').attr("content");
  // Every state-changing AJAX call carries the CSRF token (validated by Flask-WTF).
  $.ajaxSetup({
    beforeSend: function (xhr, settings) {
      if (!/^(GET|HEAD|OPTIONS|TRACE)$/i.test(settings.type) && !this.crossDomain) {
        xhr.setRequestHeader("X-CSRFToken", csrfToken);
      }
    }
  });

  var pending = 0;
  $(document).ajaxSend(function () { pending++; $("#loading-bar").removeClass("d-none"); });
  $(document).ajaxComplete(function () { pending = Math.max(0, pending - 1); if (!pending) { $("#loading-bar").addClass("d-none"); } });

  var LM = (window.LM = {});
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  /* ---------- AJAX to the client app's /ajax routes (never to the API directly) ---------- */
  LM.request = function (method, url, body) {
    var opts = { url: url, method: method, dataType: "json", headers: { "X-Requested-With": "XMLHttpRequest" } };
    if (body !== undefined && body !== null) { opts.data = JSON.stringify(body); opts.contentType = "application/json"; }
    return $.ajax(opts).fail(function (xhr) {
      // Expired / invalid API token: controlled return to the login screen.
      if (xhr.status === 401 && xhr.responseJSON && xhr.responseJSON.redirect) { window.location.href = xhr.responseJSON.redirect; }
    });
  };

  LM.errorMessage = function (xhr) {
    var err = xhr && xhr.responseJSON && xhr.responseJSON.error;
    if (err && err.message) { return err.message; }
    if (xhr && xhr.status === 0) { return "Cannot reach the server. Check your connection."; }
    return "Something went wrong. Please try again.";
  };

  /* ---------- icons & toasts ---------- */
  LM.icon = function (name) {
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "icon");
    var use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", "#i-" + name);
    svg.appendChild(use);
    return $(svg);
  };

  /** Toast notification; text is inserted as text, never HTML. */
  LM.alert = function (type, text) {
    var icon = { success: "check", danger: "x", warning: "clock", info: "zap" }[type] || "zap";
    var $t = $('<div class="lm-toast" role="status"></div>').addClass(type);
    var $close = $('<button type="button" class="t-x" aria-label="Dismiss">&times;</button>');
    $t.append($('<span class="t-ico"></span>').append(LM.icon(icon)), $('<div class="t-msg"></div>').text(text), $close);
    var dismiss = function () { $t.addClass("leaving"); setTimeout(function () { $t.remove(); }, 250); };
    $close.on("click", dismiss);
    $("#toast-area").append($t);
    setTimeout(dismiss, type === "danger" ? 8000 : 4500);
  };

  /* ---------- buttons ---------- */
  LM.busy = function ($btn, on) {
    if (on) {
      $btn.data("orig", $btn.contents().detach()).prop("disabled", true)
        .append('<span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>')
        .append(document.createTextNode("Working…"));
    } else if ($btn.data("orig")) {
      $btn.empty().append($btn.data("orig")).prop("disabled", false);
      $btn.removeData("orig");
    }
  };

  /** Runs fn(done) once at a time per element; extra clicks are ignored (no duplicate submits). */
  LM.once = function ($el, $btn, fn) {
    if ($el.data("inflight")) { return; }
    $el.data("inflight", true);
    LM.busy($btn, true);
    fn(function () { $el.data("inflight", false); LM.busy($btn, false); });
  };

  /* ---------- form helpers ---------- */
  LM.clearErrors = function ($scope) { $scope.find(".is-invalid").removeClass("is-invalid"); $scope.find(".invalid-feedback").text(""); };
  LM.showFieldErrors = function ($scope, details) {
    $.each(details || {}, function (field, message) {
      if (!message) { return; }
      var $input = $scope.find('[name="' + field + '"]').addClass("is-invalid");
      var $box = $input.parent();                         // climb until the wrapper that owns the feedback element
      while ($box.length && !$box.find(".invalid-feedback").length && !$box.is($scope)) { $box = $box.parent(); }
      $box.find(".invalid-feedback").first().text(message);
    });
  };
  LM.fieldValues = function ($form, names) {
    var out = {};
    $.each(names, function (_, n) { out[n] = $.trim($form.find('[name="' + n + '"]').val()); });
    return out;
  };

  /* ---------- formatting ---------- */
  LM.fmtDate = function (iso, withYear) {
    var p = iso.split("-");
    return parseInt(p[2], 10) + " " + MONTHS[parseInt(p[1], 10) - 1] + (withYear === false ? "" : " " + p[0]);
  };
  LM.dayCount = function (start, end) {
    if (!start || !end) { return null; }
    var n = Math.round((new Date(end) - new Date(start)) / 86400000) + 1;
    return n >= 1 ? n : null;
  };
  LM.initials = function (name) {
    var parts = $.trim(name || "?").split(/\s+/);
    return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
  };
  LM.avatarClass = function (name) {
    var h = 0; for (var i = 0; i < (name || "").length; i++) { h = (h * 31 + name.charCodeAt(i)) >>> 0; }
    return "av-" + (h % 6);
  };
  LM.avatar = function (name) { return $("<span>").addClass("avatar " + LM.avatarClass(name)).text(LM.initials(name)); };

  /* ---------- element builders (all use .text) ---------- */
  LM.chip = function (type) { return $("<span>").addClass("chip chip-" + type).text(type); };
  LM.statusBadge = function (status) { return $("<span>").addClass("pill pill-" + status).text(status); };
  LM.td = function (content, cls) {
    var $td = $("<td>");
    if (cls) { $td.addClass(cls); }
    if (content && content.jquery) { $td.append(content); } else { $td.text(content === null || content === undefined ? "" : content); }
    return $td;
  };
  LM.dateCell = function (lr) {
    var same = lr.start_date === lr.end_date;
    var $c = $("<div>").append($("<div>").addClass("date-main").text(same ? LM.fmtDate(lr.start_date) : LM.fmtDate(lr.start_date, false) + " → " + LM.fmtDate(lr.end_date)));
    if (!same) { $c.append($("<div>").addClass("date-sub").text(lr.start_date.slice(0, 4) === lr.end_date.slice(0, 4) ? lr.end_date.slice(0, 4) : "")); }
    return $c;
  };
  LM.dateRange = function (lr) { return lr.start_date === lr.end_date ? LM.fmtDate(lr.start_date) : LM.fmtDate(lr.start_date, false) + " → " + LM.fmtDate(lr.end_date); };
  LM.commentCell = function (text) { return $("<div>").addClass("comment" + (text ? "" : " none")).text(text || "—"); };
  LM.person = function (name, sub) {
    var $d = $("<div>").append($("<div>").addClass("nm").text(name));
    if (sub) { $d.append($("<small>").text(sub)); }
    return $("<div>").addClass("person").append(LM.avatar(name), $d);
  };

  LM.skeleton = function (cols, rows) {
    var out = [];
    for (var r = 0; r < (rows || 4); r++) {
      var $tr = $("<tr>");
      for (var c = 0; c < cols; c++) { $tr.append($("<td>").append($("<div>").addClass("sk").css("width", (40 + ((r * 17 + c * 23) % 45)) + "%"))); }
      out.push($tr);
    }
    return out;
  };
  LM.emptyRow = function (cols, title, text, iconName) {
    var $box = $("<div>").addClass("empty").append(
      $("<div>").addClass("empty-ico").append(LM.icon(iconName || "inbox")),
      $("<h3>").text(title));
    if (text) { $box.append($("<div>").text(text)); }
    return $("<tr>").append($("<td>").attr("colspan", cols).append($box));
  };

  LM.cacheBadge = function (state) {
    $("#cache-badge").text(state ? "cache: " + state : "").toggleClass("hit", state === "HIT");
  };

  /* ---------- summary cards (count-up + distribution bar) ---------- */
  LM.countUp = function ($el, to) {
    var from = parseInt($el.text(), 10) || 0, start = null, dur = 600;
    if (from === to) { $el.text(to); return; }
    (function step(ts) {
      start = start || ts;
      var k = Math.min(1, (ts - start) / dur);
      $el.text(Math.round(from + (to - from) * (1 - Math.pow(1 - k, 3))));
      if (k < 1) { requestAnimationFrame(step); }
    })(performance.now());
  };
  LM.renderSummary = function (data) {
    $("[data-stat]").each(function () { LM.countUp($(this), data[$(this).data("stat")] || 0); });
    var total = data.Total || 0;
    $.each(["Approved", "Pending", "Rejected"], function (_, s) {
      $("#dist .seg-" + s).css("width", total ? (100 * (data[s] || 0) / total) + "%" : "0%");
    });
    $("#dist-note").text(total ? total + " request" + (total === 1 ? "" : "s") + " in total" : "No requests yet");
    $("#nav-pending").text(data.Pending || "");
  };

  /* ---------- live "N days" pill on leave forms ---------- */
  $(document).on("change input", "[name=start_date], [name=end_date]", function () {
    var $form = $(this).closest("form"), prefix = ($form.find("[name=start_date]").attr("id") || "").replace("start_date", "");
    var n = LM.dayCount($form.find("[name=start_date]").val(), $form.find("[name=end_date]").val());
    var $pill = $form.find('[data-days-for="' + prefix + '"]');
    $pill.toggleClass("d-none", !n).text(n ? n + (n === 1 ? " day" : " days") : "");
  });

  $("[data-avatar]").each(function () { $(this).addClass(LM.avatarClass($(this).data("avatar"))).text(LM.initials($(this).data("avatar"))); });

  $("#logout-btn").on("click", function () {
    var $btn = $(this);
    LM.once($btn, $btn, function (done) {
      LM.request("POST", "/logout").done(function (res) { window.location.href = res.redirect || "/login"; })
        .fail(function () { done(); LM.alert("danger", "Logout failed. Please try again."); });
    });
  });
})(jQuery);

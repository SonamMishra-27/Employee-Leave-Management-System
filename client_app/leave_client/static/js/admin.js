/* Admin dashboard (all requests, filters, decisions) + employees page (accounts, history). */
(function ($) {
  "use strict";
  var page = $("body").data("page");
  if (page !== "admin-dashboard" && page !== "admin-employees") { return; }
  function modal(sel) { return bootstrap.Modal.getOrCreateInstance($(sel)[0]); }

  function loadSummary() {
    LM.request("GET", "/ajax/summary").done(function (res) {
      LM.renderSummary(res.data);
      var n = res.data.Pending || 0;
      $("#attention-line").text(n ? n + " request" + (n === 1 ? " needs" : "s need") + " your attention." : "You're all caught up. Nothing is waiting for review.");
    });
  }

  /* ============================ admin dashboard ============================ */
  if (page === "admin-dashboard") {
    var requests = {}, currentId = null;

    function params() {
      var p = {};
      $.each(["status", "employee_id", "from_date", "to_date", "q"], function (_, n) {
        var v = $.trim($("#filter-form").find('[name="' + n + '"]').val());
        if (v) { p[n] = v; }
      });
      return $.param(p);
    }

    function loadRequests() {
      $("#leaves-body").empty().append(LM.skeleton(8, 5));
      var qs = params();
      LM.request("GET", "/ajax/leaves" + (qs ? "?" + qs : "")).done(function (res) {
        var $body = $("#leaves-body").empty();
        LM.cacheBadge(res.cache);
        requests = {};
        if (!res.data.length) { $body.append(LM.emptyRow(8, "No requests match your filters", "Adjust or reset the filters above.", "search")); return; }
        $.each(res.data, function (_, lr) {
          requests[lr.id] = lr;
          var $action = $("<td>").addClass("text-end");
          if (lr.status === "Pending") {
            $action.append($('<button type="button" class="btn btn-sm btn-grad" data-action="decide">Review</button>').attr("data-id", lr.id));
          } else { $action.append($("<span>").addClass("text-muted small").text("Final")); }
          $body.append($("<tr>").append(
            LM.td(LM.person(lr.employee_name, lr.employee_email)), LM.td(LM.chip(lr.leave_type)), LM.td(LM.dateCell(lr)), LM.td(lr.days),
            LM.td(lr.reason, "reason-cell").attr("title", lr.reason), LM.td(LM.statusBadge(lr.status)),
            LM.td(LM.commentCell(lr.admin_comment)), $action));
        });
      }).fail(function (xhr) {
        $("#leaves-body").empty().append(LM.emptyRow(8, "Could not load requests", LM.errorMessage(xhr), "x"));
        if (xhr.status === 400) { LM.alert("danger", LM.errorMessage(xhr)); }
      });
    }

    LM.request("GET", "/ajax/employees").done(function (res) {
      $.each(res.data, function (_, e) { if (e.role === "Employee") { $("#f-employee").append($("<option>").val(e.id).text(e.full_name)); } });
    });

    $("#filter-form").on("submit", function (e) { e.preventDefault(); syncQuick(); loadRequests(); });
    $("#filter-reset").on("click", function () { $("#filter-form")[0].reset(); $("#f-status").val(""); syncQuick(); loadRequests(); });
    $("#quick-status").on("click", "button", function () { $("#f-status").val($(this).data("status") || ""); syncQuick(); loadRequests(); });
    function syncQuick() { var s = $("#f-status").val(); $("#quick-status button").each(function () { $(this).toggleClass("on", ($(this).data("status") || "") === s); }); }

    $("#leaves-body").on("click", '[data-action="decide"]', function () {
      currentId = $(this).data("id");
      var lr = requests[currentId];
      $("#decision-summary").empty().append(
        LM.person(lr.employee_name, lr.employee_email),
        $("<div>").addClass("mt-3").append(LM.chip(lr.leave_type), " ", $("<span>").addClass("days-pill").text(lr.days + (lr.days === 1 ? " day" : " days"))),
        $("<div>").addClass("fw-bold fs-5 mt-2").text(LM.dateRange(lr)),
        $("<div>").addClass("text-muted mt-1").text("“" + lr.reason + "”"));
      $("#decision-comment").val("").removeClass("is-invalid");
      $("#decision-error").text("");
      modal("#decision-modal").show();
    });

    $("#decision-modal").on("click", "[data-decision]", function () {
      var $btn = $(this), $m = $("#decision-modal");
      var body = { status: $btn.data("decision"), admin_comment: $.trim($("#decision-comment").val()) };
      LM.once($m, $btn, function (done) {
        LM.request("PATCH", "/ajax/leaves/" + currentId + "/decision", body)
          .done(function (res) { modal("#decision-modal").hide(); LM.alert("success", res.message || "Decision saved."); loadRequests(); loadSummary(); })
          .fail(function (xhr) {
            $("#decision-comment").addClass("is-invalid"); $("#decision-error").text(LM.errorMessage(xhr));
            if (xhr.status === 409) { loadRequests(); }
          })
          .always(done);
      });
    });

    loadSummary(); loadRequests();
  }

  /* ========================= employees + history ========================== */
  if (page === "admin-employees") {
    var myId = parseInt($("body").data("user-id"), 10);

    function loadEmployees() {
      $("#employees-body").empty().append(LM.skeleton(5, 4));
      LM.request("GET", "/ajax/employees").done(function (res) {
        var $body = $("#employees-body").empty();
        $("#people-count").text(res.data.length + " member" + (res.data.length === 1 ? "" : "s"));
        if (!res.data.length) { $body.append(LM.emptyRow(5, "No team members yet", "Use “Add employee” to create the first account.", "users")); return; }
        $.each(res.data, function (_, e) {
          var $sw = $('<label class="switch"><input type="checkbox"><span class="slider"></span></label>');
          $sw.find("input").prop("checked", e.is_active).prop("disabled", e.id === myId).attr("data-id", e.id).attr("aria-label", "Active");
          $body.append($("<tr>").append(
            LM.td(LM.person(e.full_name, e.email)), LM.td($("<span>").addClass("chip chip-" + e.role).text(e.role)),
            LM.td(e.total_requests, "text-center fw-bold"), LM.td($sw),
            $("<td>").addClass("text-end").append(e.role === "Employee" ?
              $('<button type="button" class="btn btn-sm btn-soft" data-history></button>').attr("data-id", e.id).attr("data-name", e.full_name).append(LM.icon("history"), " History") : "")));
        });
      }).fail(function (xhr) { $("#employees-body").empty().append(LM.emptyRow(5, "Could not load team", LM.errorMessage(xhr), "x")); });
    }

    $("#employees-body").on("change", ".switch input", function () {
      var $cb = $(this), want = $cb.prop("checked");
      $cb.prop("disabled", true);
      LM.request("PATCH", "/ajax/employees/" + $cb.data("id"), { is_active: want })
        .done(function (res) { LM.alert("success", res.message); })
        .fail(function (xhr) { $cb.prop("checked", !want); LM.alert("danger", LM.errorMessage(xhr)); })
        .always(function () { $cb.prop("disabled", false); });
    });

    $("#employees-body").on("click", "[data-history]", function () {
      var id = $(this).data("id"), name = $(this).data("name");
      $("#history-body").empty().append(LM.skeleton(5, 3));
      LM.request("GET", "/ajax/employees/" + id + "/leaves").done(function (res) {
        $("#history-title").empty().append(LM.icon("history"), " History · " + name);
        var $body = $("#history-body").empty();
        if (!res.data.length) { $body.append(LM.emptyRow(5, "No requests yet", name + " has not submitted any leave.", "calendar")); return; }
        $.each(res.data, function (_, lr) {
          $body.append($("<tr>").append(LM.td(LM.chip(lr.leave_type)), LM.td(LM.dateCell(lr)), LM.td(lr.days),
            LM.td(LM.statusBadge(lr.status)), LM.td(LM.commentCell(lr.admin_comment))));
        });
      }).fail(function (xhr) { $("#history-body").empty().append(LM.emptyRow(5, "Could not load history", LM.errorMessage(xhr), "x")); });
    });

    $("#add-employee-btn").on("click", function () {
      var $f = $("#employee-form"); $f[0].reset(); LM.clearErrors($f); modal("#employee-modal").show();
    });
    $("#employee-modal").on("shown.bs.modal", function () { $("#emp_full_name").trigger("focus"); });

    $("#employee-form").on("submit", function (e) {
      e.preventDefault();
      var $f = $(this), $btn = $f.find('button[type="submit"]');
      LM.clearErrors($f);
      var body = LM.fieldValues($f, ["full_name", "email", "role"]);
      body.password = $f.find('[name="password"]').val();
      LM.once($f, $btn, function (done) {
        LM.request("POST", "/ajax/employees", body)
          .done(function (res) { modal("#employee-modal").hide(); LM.alert("success", res.message || "Account created."); loadEmployees(); })
          .fail(function (xhr) {
            LM.showFieldErrors($f, xhr.responseJSON && xhr.responseJSON.error && xhr.responseJSON.error.details);
            LM.alert("danger", LM.errorMessage(xhr));
          })
          .always(done);
      });
    });

    loadSummary(); loadEmployees();
  }
})(jQuery);

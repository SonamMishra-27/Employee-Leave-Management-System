/* Employee dashboard + "My Leaves" page. */
(function ($) {
  "use strict";
  var page = $("body").data("page");
  if (page !== "employee-dashboard" && page !== "employee-leaves") { return; }

  var FIELDS = ["leave_type", "start_date", "end_date", "reason"];
  var statusFilter = "";
  var rows = {};          // id -> leave (to prefill the edit modal)
  var newId = null;       // highlight the row that was just created

  function loadSummary() {
    LM.request("GET", "/ajax/summary").done(function (res) { LM.renderSummary(res.data); })
      .fail(function (xhr) { LM.alert("danger", LM.errorMessage(xhr)); });
  }

  /* ----------------------------------------------------------- dashboard */
  function greeting() {
    var h = new Date().getHours(), part = h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
    var first = String($("body").data("user-name") || "").split(" ")[0];
    $("#greeting").text(part + ", " + first + " 👋");
    $("#today-line").text(new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" }));
  }

  function renderNext(list) {
    var today = new Date().toISOString().slice(0, 10);
    var upcoming = $.grep(list, function (lr) { return lr.end_date >= today && lr.status !== "Rejected"; })
      .sort(function (a, b) { return a.start_date < b.start_date ? -1 : 1; })[0];
    var $box = $("#next-leave").empty();
    if (!upcoming) {
      $box.append($("<div>").addClass("text-muted").text("No upcoming leave. Time to plan a break?"));
      return;
    }
    var diff = Math.round((new Date(upcoming.start_date) - new Date(today)) / 86400000);
    $box.append(
      $("<div>").addClass("mb-2").append(LM.chip(upcoming.leave_type), " ", LM.statusBadge(upcoming.status)),
      $("<div>").addClass("fs-5 fw-bold").text(LM.dateRange(upcoming)),
      $("<div>").addClass("text-muted small").text(upcoming.days + (upcoming.days === 1 ? " day" : " days") +
        (diff > 0 ? " · starts in " + diff + (diff === 1 ? " day" : " days") : " · happening now")));
  }

  function loadRecent() {
    $("#recent-body").empty().append(LM.skeleton(5, 4));
    LM.request("GET", "/ajax/leaves").done(function (res) {
      var $body = $("#recent-body").empty();
      LM.cacheBadge(res.cache);
      renderNext(res.data);
      if (!res.data.length) { $body.append(LM.emptyRow(5, "No leave requests yet", "Create your first request to see it here.", "calendar")); return; }
      $.each(res.data.slice(0, 6), function (_, lr) {
        $body.append($("<tr>").append(LM.td(LM.chip(lr.leave_type)), LM.td(LM.dateCell(lr)), LM.td(lr.days),
          LM.td(LM.statusBadge(lr.status)), LM.td(LM.commentCell(lr.admin_comment))));
      });
    }).fail(function (xhr) {
      $("#recent-body").empty().append(LM.emptyRow(5, "Could not load requests", LM.errorMessage(xhr), "x"));
      $("#next-leave").empty().text("—");
    });
  }

  /* ------------------------------------------------------------ my leaves */
  function loadLeaves() {
    $("#leaves-body").empty().append(LM.skeleton(6, 4));
    LM.request("GET", "/ajax/leaves" + (statusFilter ? "?status=" + encodeURIComponent(statusFilter) : "")).done(function (res) {
      var $body = $("#leaves-body").empty();
      LM.cacheBadge(res.cache);
      rows = {};
      if (!res.data.length) {
        $body.append(LM.emptyRow(6, statusFilter ? "No " + statusFilter.toLowerCase() + " requests" : "No requests yet",
          statusFilter ? "Try another filter." : "Submit your first request using the form.", "calendar"));
        return;
      }
      $.each(res.data, function (_, lr) {
        rows[lr.id] = lr;
        var $actions = $("<td>").addClass("text-end text-nowrap");
        if (lr.status === "Pending") {
          $actions.append(
            $('<button type="button" class="btn btn-sm btn-soft me-1" data-action="edit" title="Edit"></button>').attr("data-id", lr.id).append(LM.icon("edit")),
            $('<button type="button" class="btn btn-sm btn-soft-danger" data-action="cancel" title="Cancel request"></button>').attr("data-id", lr.id).append(LM.icon("trash")));
        } else { $actions.append($("<span>").addClass("text-muted small").text("Final")); }
        var $tr = $("<tr>").append(LM.td(LM.chip(lr.leave_type)),
          LM.td($("<div>").append(LM.dateCell(lr), $("<div>").addClass("date-sub").text(lr.days + (lr.days === 1 ? " day" : " days")))),
          LM.td(lr.reason, "reason-cell").attr("title", lr.reason), LM.td(LM.statusBadge(lr.status)), LM.td(LM.commentCell(lr.admin_comment)), $actions);
        if (lr.id === newId) { $tr.addClass("row-new"); newId = null; }
        $body.append($tr);
      });
    }).fail(function (xhr) { $("#leaves-body").empty().append(LM.emptyRow(6, "Could not load requests", LM.errorMessage(xhr), "x")); });
  }

  function dateProblem(values) {
    if (values.start_date && values.end_date && values.end_date < values.start_date) {
      return { end_date: "End date must not be before the start date" };   // UX only; the API re-validates
    }
    return null;
  }
  function readFields($form) {
    var v = {}; $.each(FIELDS, function (_, f) { v[f] = $.trim($form.find('[name="' + f + '"]').val()); }); return v;
  }
  function modal(sel) { return bootstrap.Modal.getOrCreateInstance($(sel)[0]); }

  $("#leave-form").on("submit", function (event) {
    event.preventDefault();
    var $form = $(this), $btn = $form.find('button[type="submit"]');
    LM.clearErrors($form);
    var values = readFields($form), early = dateProblem(values);
    if (early) { LM.showFieldErrors($form, early); return; }
    LM.once($form, $btn, function (done) {
      LM.request("POST", "/ajax/leaves", values)
        .done(function (res) {
          LM.alert("success", res.message || "Leave request submitted.");
          newId = res.data && res.data.id;
          $form[0].reset(); $form.find("[data-days-for]").addClass("d-none");
          statusFilter = ""; $("#filter-status button").removeClass("on").first().addClass("on");
          loadLeaves(); loadSummary();                 // refresh sections without a page reload
        })
        .fail(function (xhr) {
          LM.showFieldErrors($form, xhr.responseJSON && xhr.responseJSON.error && xhr.responseJSON.error.details);
          LM.alert("danger", LM.errorMessage(xhr));
        })
        .always(done);
    });
  });

  var cancelId = null;
  $("#leaves-body").on("click", "[data-action]", function () {
    var id = $(this).data("id"), action = $(this).data("action"), lr = rows[id];
    if (action === "edit") {
      var $f = $("#edit-form"); LM.clearErrors($f);
      $f.find('[name="id"]').val(id);
      $.each(FIELDS, function (_, f) { $f.find('[name="' + f + '"]').val(lr[f]); });
      $f.find("[name=start_date]").trigger("change");
      modal("#edit-modal").show();
    } else {
      cancelId = id;
      $("#cancel-text").text("Your " + lr.leave_type + " request for " + LM.dateRange(lr) + " will be removed. This cannot be undone.");
      modal("#cancel-modal").show();
    }
  });

  $("#cancel-confirm").on("click", function () {
    var $btn = $(this);
    LM.once($btn, $btn, function (done) {
      LM.request("DELETE", "/ajax/leaves/" + cancelId)
        .done(function (res) { modal("#cancel-modal").hide(); LM.alert("success", res.message || "Request cancelled."); loadLeaves(); loadSummary(); })
        .fail(function (xhr) { modal("#cancel-modal").hide(); LM.alert("danger", LM.errorMessage(xhr)); loadLeaves(); })
        .always(done);
    });
  });

  $("#edit-form").on("submit", function (event) {
    event.preventDefault();
    var $form = $(this), $btn = $form.find('button[type="submit"]');
    LM.clearErrors($form);
    var values = readFields($form), early = dateProblem(values);
    if (early) { LM.showFieldErrors($form, early); return; }
    LM.once($form, $btn, function (done) {
      LM.request("PUT", "/ajax/leaves/" + $form.find('[name="id"]').val(), values)
        .done(function (res) { modal("#edit-modal").hide(); LM.alert("success", res.message || "Request updated."); loadLeaves(); })
        .fail(function (xhr) {
          LM.showFieldErrors($form, xhr.responseJSON && xhr.responseJSON.error && xhr.responseJSON.error.details);
          LM.alert("danger", LM.errorMessage(xhr));
        })
        .always(done);
    });
  });

  $("#filter-status").on("click", "button", function () {
    $(this).addClass("on").siblings().removeClass("on");
    statusFilter = $(this).data("status") || "";
    loadLeaves();
  });

  loadSummary();
  if (page === "employee-dashboard") { greeting(); loadRecent(); } else { loadLeaves(); }
})(jQuery);

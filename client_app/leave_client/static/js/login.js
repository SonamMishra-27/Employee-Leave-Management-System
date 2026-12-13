(function ($) {
  "use strict";
  $("#pw-toggle").on("click", function () {
    var $pw = $("#password"), show = $pw.attr("type") === "password";
    $pw.attr("type", show ? "text" : "password");
    $(this).attr("aria-label", show ? "Hide password" : "Show password");
  });

  $("#login-form").on("submit", function (event) {
    event.preventDefault();                       // AJAX login (no full-page post)
    var $form = $(this), $btn = $form.find('button[type="submit"]');
    LM.clearErrors($form);
    var values = LM.fieldValues($form, ["email"]);
    values.password = $form.find('[name="password"]').val();   // never trim passwords
    var missing = {};
    if (!values.email) { missing.email = "Please enter your email."; }
    if (!values.password) { missing.password = "Please enter your password."; }
    if (!$.isEmptyObject(missing)) { LM.showFieldErrors($form, missing); return; }

    LM.once($form, $btn, function (done) {
      LM.request("POST", "/login", values)
        .done(function (res) { LM.alert("success", "Signed in. Redirecting…"); window.location.href = res.redirect; })
        .fail(function (xhr) {
          done();
          $form.find('[name="password"]').val("").trigger("focus");
          LM.alert("danger", LM.errorMessage(xhr));
        });
    });
  });
})(jQuery);

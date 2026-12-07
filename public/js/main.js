const applyTheme = (theme) => {
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.colorScheme = theme;

  const themeColor = document.querySelector('meta[name="theme-color"]');
  if (themeColor) themeColor.content = theme === "dark" ? "#102018" : "#123b2b";

  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
    button.setAttribute("aria-pressed", String(theme === "dark"));
    button.setAttribute("aria-label", `Switch to ${theme === "dark" ? "light" : "dark"} mode`);
    button.setAttribute("title", `Switch to ${theme === "dark" ? "light" : "dark"} mode`);
  });
};

document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
  button.addEventListener("click", () => {
    const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    applyTheme(theme);
    try {
      localStorage.setItem("theme", theme);
    } catch (error) {
      console.error("Could not save the selected color theme.", error);
    }
  });
});

const systemTheme = window.matchMedia("(prefers-color-scheme: dark)");
systemTheme.addEventListener("change", (event) => {
  let savedTheme = null;
  try {
    savedTheme = localStorage.getItem("theme");
  } catch (error) {
    console.error("Could not read the saved color theme.", error);
  }
  if (savedTheme !== "light" && savedTheme !== "dark") {
    applyTheme(event.matches ? "dark" : "light");
  }
});

const projectFilters = document.querySelectorAll("[data-project-filter]");
const projectCards = document.querySelectorAll(".showcase-card[data-category]");
const projectEmptyState = document.querySelector("#project-empty-state");

if (projectFilters.length > 0 && projectCards.length > 0 && projectEmptyState) {
  projectFilters.forEach((filter) => {
    filter.addEventListener("click", () => {
      const selectedCategory = filter.dataset.projectFilter;
      let visibleProjects = 0;

      projectFilters.forEach((button) => {
        const isSelected = button === filter;
        button.setAttribute("aria-pressed", String(isSelected));
        button.classList.toggle("is-active", isSelected);
      });

      projectCards.forEach((card) => {
        const matches = selectedCategory === "all" || card.dataset.category === selectedCategory;
        card.hidden = !matches;
        if (matches) visibleProjects += 1;
      });

      projectEmptyState.hidden = visibleProjects > 0;
    });
  });
}

const contactForm = document.querySelector("#contact-form");
if (contactForm instanceof HTMLFormElement) {
  const errorMessage = document.querySelector("#contact-error");
  const successMessage = document.querySelector("#contact-success");
  const submitButton = contactForm.querySelector('button[type="submit"]');
  const submitLabel = contactForm.querySelector("[data-submit-label]");
  const emailInput = contactForm.elements.namedItem("email");
  const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  let isSubmitting = false;

  const hideFormMessages = () => {
    if (errorMessage instanceof HTMLElement) errorMessage.hidden = true;
    if (successMessage instanceof HTMLElement) successMessage.hidden = true;
  };

  contactForm.querySelectorAll("input, textarea").forEach((field) => {
    field.addEventListener("input", () => {
      if (field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement) {
        field.removeAttribute("aria-invalid");
        if (field instanceof HTMLInputElement && field.type === "email") {
          field.setCustomValidity("");
        }
      }
      hideFormMessages();
    });
  });

  contactForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (isSubmitting) return;
    hideFormMessages();

    contactForm.querySelectorAll("input:not([type='hidden']), textarea").forEach((field) => {
      if (field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement) {
        field.value = field.value.trim();
        field.removeAttribute("aria-invalid");
      }
    });

    if (emailInput instanceof HTMLInputElement) {
      emailInput.setCustomValidity(
        emailInput.value && !emailPattern.test(emailInput.value)
          ? "Enter an email address in a valid format, such as name@example.com."
          : "",
      );
    }

    if (!contactForm.checkValidity()) {
      contactForm.querySelectorAll("input, textarea").forEach((field) => {
        if ((field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement) && !field.validity.valid) {
          field.setAttribute("aria-invalid", "true");
        }
      });
      if (errorMessage instanceof HTMLElement) {
        errorMessage.textContent = "Please complete each required field and enter a valid email address.";
        errorMessage.hidden = false;
      }
      contactForm.reportValidity();
      const firstInvalidField = contactForm.querySelector(":invalid");
      if (firstInvalidField instanceof HTMLElement) firstInvalidField.focus();
      return;
    }

    isSubmitting = true;
    if (submitButton instanceof HTMLButtonElement) submitButton.disabled = true;
    if (submitLabel instanceof HTMLElement) submitLabel.textContent = "Sending...";

    try {
      const formData = new FormData(contactForm);
      const response = await fetch(contactForm.action, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": String(formData.get("csrf_token") || ""),
        },
        body: JSON.stringify(Object.fromEntries(formData)),
      });
      const result = await response.json();

      if (!response.ok || !result.ok) {
        if (errorMessage instanceof HTMLElement) {
          errorMessage.textContent = result.error || "Your message could not be sent right now. Please try again or email me directly.";
          errorMessage.hidden = false;
        }
        return;
      }

      contactForm.reset();
      contactForm.querySelectorAll('[aria-invalid="true"]').forEach((field) => field.removeAttribute("aria-invalid"));
      if (emailInput instanceof HTMLInputElement) emailInput.setCustomValidity("");
      if (successMessage instanceof HTMLElement) {
        successMessage.textContent =
          result.warning || "Your message was sent successfully. Thank you for getting in touch.";
        successMessage.hidden = false;
      }
    } catch (error) {
      console.error("The contact form request failed.", error);
      if (errorMessage instanceof HTMLElement) {
        errorMessage.textContent = "Your message could not be sent right now. Please try again or email me directly.";
        errorMessage.hidden = false;
      }
    } finally {
      isSubmitting = false;
      if (submitButton instanceof HTMLButtonElement) submitButton.disabled = false;
      if (submitLabel instanceof HTMLElement) submitLabel.textContent = "Send message";
    }
  });
}

const menuToggle = document.querySelector(".menu-toggle");
const navigationMenu = document.querySelector(".navigation-menu");

if (menuToggle && navigationMenu) {
  const closeMenu = () => {
    menuToggle.setAttribute("aria-expanded", "false");
    menuToggle.setAttribute("aria-label", "Open navigation menu");
    navigationMenu.classList.remove("is-open");
  };

  menuToggle.addEventListener("click", () => {
    const isExpanded = menuToggle.getAttribute("aria-expanded") === "true";
    menuToggle.setAttribute("aria-expanded", String(!isExpanded));
    menuToggle.setAttribute("aria-label", isExpanded ? "Open navigation menu" : "Close navigation menu");
    navigationMenu.classList.toggle("is-open", !isExpanded);
  });

  navigationMenu.addEventListener("click", (event) => {
    if (event.target instanceof HTMLAnchorElement) closeMenu();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && menuToggle.getAttribute("aria-expanded") === "true") {
      closeMenu();
      menuToggle.focus();
    }
  });
}

document.querySelectorAll("[data-current-year]").forEach((element) => {
  element.textContent = String(new Date().getFullYear());
});

document.querySelectorAll(".profile-photo").forEach((profilePhoto) => {
  if (!(profilePhoto instanceof HTMLImageElement)) return;
  profilePhoto.addEventListener("load", () => {
    profilePhoto.hidden = false;
  });
  profilePhoto.addEventListener("error", () => {
    profilePhoto.hidden = true;
  });
  if (profilePhoto.complete && profilePhoto.naturalWidth > 0) profilePhoto.hidden = false;
});

applyTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");

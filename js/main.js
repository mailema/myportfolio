// Set project statuses here and add verified HTTPS repository/demo URLs when available.
const projectConfiguration = {
  "gdss-yandutse": {
    status: "Completed",
    github: "",
    demo: "",
  },
  rifco: {
    status: "Completed",
    github: "",
    demo: "",
  },
  "task-manager": {
    status: "Completed",
    github: "",
    demo: "",
  },
  "multi-school": {
    status: "In Progress",
    github: "",
    demo: "",
  },
};

// Add verified HTTPS profile URLs here when they are available.
const contactProfileConfiguration = {
  github: "https://github.com/mailema",
  linkedin: "",
};

document.querySelectorAll("[data-contact-profile]").forEach((link) => {
  const profileUrl = contactProfileConfiguration[link.dataset.contactProfile];
  if (!profileUrl) return;

  let parsedUrl;
  try {
    parsedUrl = new URL(profileUrl);
  } catch (error) {
    console.error(`Invalid ${link.dataset.contactProfile} profile URL.`, error);
    return;
  }

  if (parsedUrl.protocol !== "https:") {
    console.error(`${link.dataset.contactProfile} profile links must use HTTPS.`);
    return;
  }

  link.href = parsedUrl.href;
  link.hidden = false;
  link.setAttribute(
    "aria-label",
    `${link.dataset.contactProfile === "github" ? "GitHub" : "LinkedIn"} profile`,
  );
  const placeholder = document.querySelector(`[data-profile-placeholder="${link.dataset.contactProfile}"]`);
  if (placeholder) placeholder.hidden = true;
});

document.querySelectorAll(".showcase-card[data-project-id]").forEach((card) => {
  const project = projectConfiguration[card.dataset.projectId];
  if (!project) return;

  const status = card.querySelector("[data-project-status]");
  if (status) {
    status.textContent = project.status;
    status.classList.add(project.status.toLowerCase().replace(/[^a-z0-9]+/g, "-"));
  }

  card.querySelectorAll("[data-project-link]").forEach((link) => {
    const projectUrl = project[link.dataset.projectLink];
    if (!projectUrl) return;

    let parsedUrl;
    try {
      parsedUrl = new URL(projectUrl);
    } catch (error) {
      console.error(`Invalid ${link.dataset.projectLink} URL for project "${card.dataset.projectId}".`, error);
      return;
    }

    if (parsedUrl.protocol !== "https:") {
      console.error(`Project links must use HTTPS: "${card.dataset.projectId}".`);
      return;
    }

    link.href = parsedUrl.href;
    link.hidden = false;
  });
});

document.querySelectorAll(".project-showcase-image img").forEach((image) => {
  const showScreenshot = () => {
    image.hidden = false;
    const placeholder = image.parentElement?.querySelector(".project-image-placeholder");
    if (placeholder) placeholder.hidden = true;
  };

  image.addEventListener("load", showScreenshot);
  if (image.complete && image.naturalWidth > 0) showScreenshot();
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
  // Configure an HTTPS backend endpoint that accepts JSON and returns 2xx only after delivery.
  const contactFormEndpoint = "";
  const errorMessage = document.querySelector("#contact-error");
  const successMessage = document.querySelector("#contact-success");
  const setupNote = document.querySelector("[data-form-setup-note]");
  const submitButton = contactForm.querySelector('button[type="submit"]');
  const submitLabel = contactForm.querySelector("[data-submit-label]");
  const emailInput = contactForm.elements.namedItem("email");
  const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  let isSubmitting = false;
  let configuredEndpoint = "";
  let endpointConfigurationError = false;

  if (contactFormEndpoint) {
    try {
      const endpoint = new URL(contactFormEndpoint);
      if (endpoint.protocol !== "https:") {
        throw new Error("The configured contact form endpoint must use HTTPS.");
      }
      configuredEndpoint = endpoint.href;
      if (setupNote instanceof HTMLElement) setupNote.hidden = true;
    } catch (error) {
      endpointConfigurationError = true;
      console.error("The configured contact form endpoint must be a valid HTTPS URL.", error);
    }
  }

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

    contactForm.querySelectorAll("input, textarea").forEach((field) => {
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

    if (!configuredEndpoint) {
      if (errorMessage instanceof HTMLElement) {
        errorMessage.textContent = endpointConfigurationError
          ? "The contact form is temporarily unavailable. Please email ismailaufiydt@gmail.com directly."
          : "This form is not connected to an email service yet. Please email ismailaufiydt@gmail.com directly.";
        errorMessage.hidden = false;
      }
      return;
    }

    isSubmitting = true;
    if (submitButton instanceof HTMLButtonElement) submitButton.disabled = true;
    if (submitLabel instanceof HTMLElement) submitLabel.textContent = "Sending...";

    try {
      const response = await fetch(configuredEndpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(contactForm))),
      });

      if (!response.ok) {
        console.error(`Contact form endpoint returned HTTP ${response.status}.`);
        if (errorMessage instanceof HTMLElement) {
          errorMessage.textContent = "Your message could not be sent right now. Please try again or email me directly.";
          errorMessage.hidden = false;
        }
        return;
      }

      contactForm.reset();
      contactForm.querySelectorAll('[aria-invalid="true"]').forEach((field) => field.removeAttribute("aria-invalid"));
      if (emailInput instanceof HTMLInputElement) emailInput.setCustomValidity("");
      if (successMessage instanceof HTMLElement) {
        successMessage.textContent = "Your message was sent successfully. Thank you for getting in touch.";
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
    if (event.target instanceof HTMLAnchorElement) {
      closeMenu();
    }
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

const profilePhoto = document.querySelector(".profile-photo");
if (profilePhoto instanceof HTMLImageElement) {
  profilePhoto.addEventListener("load", () => {
    profilePhoto.hidden = false;
  });
  profilePhoto.addEventListener("error", () => {
    profilePhoto.hidden = true;
  });
  if (profilePhoto.complete && profilePhoto.naturalWidth > 0) {
    profilePhoto.hidden = false;
  }
}

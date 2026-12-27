/**
 * Character counter functionality for form inputs
 */

document.addEventListener('DOMContentLoaded', function() {
    // Setup character counters for title inputs
    const titleInputs = document.querySelectorAll('input[name="title"]');
    titleInputs.forEach(input => {
        setupCharacterCounter(input, 100, 'title-counter');
    });

    // Setup character counters for description textareas
    const descriptionInputs = document.querySelectorAll('textarea[name="description"]');
    descriptionInputs.forEach(input => {
        setupCharacterCounter(input, 500, 'description-counter');
    });

    // Setup delete confirmation
    setupDeleteConfirmation();
});

/**
 * Setup character counter for an input element
 * @param {HTMLElement} element - The input or textarea element
 * @param {number} maxLength - Maximum allowed length
 * @param {string} counterId - ID of the counter display element
 */
function setupCharacterCounter(element, maxLength, counterId) {
    const counterElement = document.getElementById(counterId);
    if (!counterElement) {
        return;
    }

    // Update counter on input
    element.addEventListener('input', function() {
        const remaining = maxLength - this.value.length;
        counterElement.textContent = remaining;
        counterElement.className = 'char-counter';
        
        if (remaining < 0) {
            counterElement.classList.add('error');
        } else if (remaining < 10) {
            counterElement.classList.add('warning');
        }
    });

    // Initialize counter
    counterElement.textContent = maxLength;
}

/**
 * Setup delete confirmation for delete buttons
 */
function setupDeleteConfirmation() {
    const deleteButtons = document.querySelectorAll('.delete-btn');
    deleteButtons.forEach(button => {
        button.addEventListener('click', function(e) {
            if (!confirm('آیا میخواهید این کار را حذف کنید؟\nAre you sure you want to delete this task?')) {
                e.preventDefault();
            }
        });
    });
}

/**
 * Validate form before submission
 */
function validateForm(formElement) {
    const title = formElement.querySelector('input[name="title"]').value.trim();
    const description = formElement.querySelector('textarea[name="description"]').value.trim();

    // Validate title
    if (title.length < 3) {
        alert('عنوان باید حداقل 3 کاراکتر باشد\nTitle must be at least 3 characters');
        return false;
    }
    if (title.length > 100) {
        alert('عنوان نمیتواند بیش از 100 کاراکتر باشد\nTitle cannot exceed 100 characters');
        return false;
    }

    // Validate description
    if (description.length > 500) {
        alert('توضیحات نمیتواند بیش از 500 کاراکتر باشد\nDescription cannot exceed 500 characters');
        return false;
    }

    return true;
}

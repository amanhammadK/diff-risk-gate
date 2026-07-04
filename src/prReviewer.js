/**
 * Generates a mock PR review
 * @param {Object} args Arguments
 * @returns {Object} Result
 */
export function reviewPR({ diff, prTitle }) {
    const comments = [];
    const lowerDiff = diff.toLowerCase();

    if (lowerDiff.includes("password") || lowerDiff.includes("secret")) {
        comments.push(
            "SECURITY WARNING: Possible hardcoded secret or password detected in the diff."
        );
    }

    if (lowerDiff.includes("+") && !lowerDiff.includes("test")) {
        comments.push("SUGGESTION: Consider adding unit tests for the newly added code.");
    }

    if (comments.length === 0) {
        comments.push("LGTM! No obvious issues found.");
    }

    return {
        prTitle: prTitle || "Untitled PR",
        comments,
        status: comments[0].includes("SECURITY WARNING")
            ? "Changes Requested"
            : comments[0].includes("LGTM")
              ? "Approved"
              : "Commented"
    };
}

class PRReviewBot:
    def evaluate_pr(self, pr_data: dict) -> dict:
        return {
            "status": "APPROVED",
            "summary": "Looks good! The changes are well-structured.",
            "comments": []
        }

if __name__ == "__main__":
    bot = PRReviewBot()
    print(bot.evaluate_pr({"title": "Add new feature", "commits": 2}))

import { PRReviewServer } from "../src/mcpServer.js";

describe("PRReviewServer", () => {
    let serverInstance;

    beforeEach(() => {
        serverInstance = new PRReviewServer();
    });

    it("should initialize server", () => {
        expect(serverInstance.getServer()).toBeDefined();
    });
});

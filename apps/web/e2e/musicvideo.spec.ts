import { expect, test } from "@playwright/test";
import { mockApi } from "./mock-api";

// Music Video on the web (ADR-0112, MU7): the shared screen draws from the menu, with its way to start a project.

test.beforeEach(async ({ page }) => {
  await mockApi(page);
});

test("Music Video opens from the side menu and offers a new music video", async ({ page }) => {
  await page.goto("/image");
  if ((page.viewportSize()?.width ?? 1280) < 768) {
    await page.getByRole("button", { name: /show or hide the side panel/i }).click();
  }
  const link = page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Music Video" });
  await expect(link).toHaveAttribute("href", "/musicvideo");
  await page.goto("/musicvideo"); // on a phone the panel stays open over the page after a click
  await expect(page.getByText("No music videos yet")).toBeVisible();
  await expect(page.getByRole("button", { name: /New music video/ }).first()).toBeVisible();
  await expect(page.getByText("Music Video could not be reached")).toHaveCount(0);
});

import { expect, test } from '@playwright/test'

async function login(page, role) {
  await page.goto('/login')
  await page.getByLabel('Email address').fill(`${role}@flowpilot.test`)
  await page.getByLabel('Password', { exact: true }).fill('FlowPilot-demo-2026')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page).toHaveURL(/\/overview$/)
}

test('local builder saves a generated draft and opens optimization in the editor', async ({ page }) => {
  await login(page, 'admin')
  await page.getByRole('link', { name: 'AI Builder', exact: true }).click()
  await page.getByLabel('Process description').fill('Create a student leave application workflow named Local Leave Example. Faculty approves leaves up to three days and HOD approval is required for longer leaves.')
  await page.getByRole('button', { name: 'Generate workflow', exact: true }).click()
  await expect(page.getByText('Generated using FlowPilot Local ML')).toBeVisible()
  await expect(page.getByText('HOD review', { exact: true })).toBeVisible()
  await page.getByRole('link', { name: 'Review in visual editor' }).click()
  await page.getByRole('button', { name: 'Optimize', exact: true }).click()
  await page.getByRole('button', { name: 'Analyze workflow', exact: true }).click()
  await expect(page.getByText('No structural issues found.')).toBeVisible()
})

test('intelligence dashboard shows trained models, actual processing history, and an assistant', async ({ page }) => {
  await login(page, 'admin')
  await page.getByRole('link', { name: 'AI & ML Intelligence', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'AI & ML Intelligence Dashboard' })).toBeVisible()
  await expect(page.getByText('Gemini unavailable or disabled')).toBeVisible()
  await expect(page.getByText('Workflow category · Ready')).toBeVisible()
  const history = page.getByRole('heading', { name: 'Processing history' }).locator('..').locator('..').locator('..')
  await expect(history.getByText('Analyze application').first()).toBeVisible()
  await page.getByRole('link', { name: 'Assistant', exact: true }).first().click()
  await page.getByRole('textbox', { name: 'Question' }).fill('How many applications are pending?')
  await page.getByRole('button', { name: 'Ask assistant' }).click()
  await expect(page.getByText('matching applications in your accessible records', { exact: false })).toBeVisible()
})

test('faculty can save a human review override and student cannot access model operations', async ({ page }) => {
  await login(page, 'faculty')
  await page.getByRole('link', { name: 'Pending Approvals', exact: true }).click()
  await page.getByRole('link', { name: 'Open', exact: true }).first().click()
  await expect(page.getByRole('heading', { name: 'Application intelligence', exact: true })).toBeVisible()
  await page.getByLabel('Mark current flags reviewed').check()
  await page.getByLabel('Human priority override').selectOption('HIGH')
  await page.getByLabel('Review notes and corrections').fill('Human review recorded by browser test.')
  await page.getByRole('button', { name: 'Save review note' }).click()
  await expect(page.getByText('Human priority · High')).toBeVisible()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await login(page, 'student')
  await page.goto('/hybrid')
  await expect(page).toHaveURL(/\/overview$/)
  await page.goto('/assistant')
  await expect(page.getByRole('heading', { name: 'FlowPilot assistant' })).toBeVisible()
})

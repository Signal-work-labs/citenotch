const assert = require('node:assert/strict');
const path = require('node:path');
const { chromium } = require('playwright');

async function run() {
  const [, , url, fixture] = process.argv;
  const channel = process.env.CITENOTCH_CHROMIUM_CHANNEL;
  const browser = await chromium.launch(channel ? { channel } : {});
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 800 } });
    page.setDefaultTimeout(6000);
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(url + '/login');
    await page.getByLabel('Email').fill('junior@firm.in');
    await page.getByLabel('Password').fill(process.env.CITENOTCH_SMOKE_PASSWORD);
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();

    await page.locator('input[type=file]').setInputFiles(fixture);
    await page.getByRole('button', { name: 'Check brief', exact: true }).click();
    await page.getByRole('heading', { name: 'Citation findings', exact: true }).waitFor();
    const location = page.getByRole('link', { name: 'PDF page 3 (opens in a new tab)', exact: true });
    assert.match(await location.getAttribute('href'), /^blob:.*#page=3$/);
    await page.getByText('Record review', { exact: true }).click();
    await page.locator('[data-decision]').selectOption('unresolved');
    await page.locator('[data-review-note]').fill('Check the independently held source.');
    await page.getByRole('button', { name: 'Save review', exact: true }).click();
    await page.getByLabel('Review title', { exact: true }).fill('Fictional saved PDF');
    await page.getByRole('button', { name: 'Save to my account' }).click();
    await page.getByRole('button', { name: 'Update saved review', exact: true }).waitFor();

    await page.getByRole('link', { name: 'Saved reviews', exact: true }).click();
    await page.getByRole('link', { name: 'Fictional saved PDF', exact: true }).click();
    await page.getByRole('heading', { name: 'Citation findings', exact: true }).waitFor();
    assert.equal(await page.locator('[data-decision]').inputValue(), 'unresolved');
    assert.equal(await page.locator('[data-review-note]').inputValue(), 'Check the independently held source.');
    await page.getByText('PDF page 3', { exact: true }).waitFor();
    assert.equal(await location.count(), 0);
    await page.locator('.report-options summary').click();
    await page.getByRole('button', {name:'Table of authorities', exact:true}).click();
    const panel=page.locator('#authorities-panel');
    await panel.waitFor();
    assert.match(await panel.innerText(), /Alder v\. Birch/);
    assert.match(await panel.innerText(), /Unresolved/);
    const downloadPromise=page.waitForEvent('download');
    await page.getByRole('button',{name:'Download DOCX',exact:true}).click();
    await (await downloadPromise).saveAs(path.join(path.dirname(fixture),'authorities.docx'));
    await page.evaluate(()=>document.body.classList.add('printing-authorities'));
    await page.emulateMedia({media:'print'});
    await page.pdf({path:path.join(path.dirname(fixture),'authorities.pdf'),format:'A4',landscape:true});
    await page.emulateMedia({media:'screen'});
    await page.goto(url+'/quick-check');
    await page.getByLabel('Citation or case name').fill('2025 INSC 1111');
    await page.getByLabel('Optional quotation').fill('The fictional record contains evidence for this test.');
    await page.getByRole('button',{name:'Check citation or quotation'}).click();
    await page.getByText('quote matches the cited case word for word').waitFor();
    await page.getByRole('link',{name:'Fictional Alder v. Cedar',exact:true}).click();
    await page.getByText('Indexed extracted text', {exact:false}).waitFor();
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
}

run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});

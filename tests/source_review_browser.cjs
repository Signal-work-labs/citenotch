const assert = require('node:assert/strict');
const fs = require('node:fs');
const {chromium} = require('playwright');

async function run() {
  const url=process.argv[2], channel=process.env.CITENOTCH_CHROMIUM_CHANNEL;
  const browser=await chromium.launch(channel ? {channel} : {});
  let blocked=[];
  async function login(email) {
    const context=await browser.newContext({viewport:{width:390,height:800}});
    await context.route('**/*', async route=>{
      const at=route.request().url();
      if(at.startsWith(url+'/')) return route.continue();
      // Do not fetch a real court PDF during synthetic browser CI.
      blocked.push(at);
      if(at.startsWith('https://api.sci.gov.in/jonew/judis/')) return route.fulfill({status:200,body:'Fictional external source fixture'});
      return route.abort();
    });
    const page=await context.newPage();
    page.setDefaultTimeout(6000);
    await page.goto(url+'/login');
    await page.getByLabel('Email').fill(email);
    await page.getByLabel('Password').fill(process.env.CITENOTCH_SMOKE_PASSWORD);
    await page.getByRole('button',{name:'Sign in',exact:true}).click();
    await page.getByRole('heading',{name:'Check citations in a brief',exact:true}).waitFor();
    return page;
  }
  try {
    const page=await login('boss@firm.in');
    await page.locator('summary').filter({hasText:'Sources & help'}).click();
    await page.getByRole('link',{name:'Historical citations',exact:true}).click();
    await page.getByLabel('Exact citation, date or year').fill('2007 INSC 29');
    await page.getByRole('button',{name:'Search catalog'}).click();
    await page.getByRole('link',{name:'Open independent source review'}).click();
    await page.getByRole('heading',{name:'Judgment source review'}).waitFor();
    assert.match(await page.locator('main').innerText(), /Not verified for quotations or index admission/);
    for(const width of [390,768,1024,1440]) {
      await page.setViewportSize({width,height:800});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,`overflow at ${width}`);
    }
    await page.locator('input[name=pages][value="1"]').check();
    const tabPromise=page.context().waitForEvent('page');
    await page.getByRole('link',{name:'Official page 1',exact:true}).click();
    const tab=await tabPromise;
    await tab.getByText('Fictional external source fixture').waitFor();
    await tab.close();
    assert.equal(await page.locator('input[name=pages][value="1"]').isChecked(),true);
    const draftPromise=page.context().waitForEvent('page');
    await page.getByRole('link',{name:'Open pinned review-only draft (new tab)',exact:true}).click();
    const draft=await draftPromise;
    await draft.getByText('Not verified for quotations.',{exact:false}).first().waitFor();
    await draft.close();
    for(const box of await page.locator('input[name=pages], input[name=checks]').all()) await box.check();
    await page.locator('input[name=outcome][value=matches]').check();
    await page.getByRole('button',{name:'Record my independent review'}).click();
    await page.getByText('Your immutable receipt:',{exact:false}).waitFor();
    const downloadPromise=page.waitForEvent('download');
    await page.getByRole('link',{name:'Download my review receipt (JSON)'}).click();
    const receipt=JSON.parse(fs.readFileSync(await (await downloadPromise).path(),'utf8'));
    assert.equal(receipt.admitted_text_count,0);
    assert.equal(receipt.eligible_for_quote_or_index,false);
    assert.equal(receipt.source_verified,false);
    assert.equal(receipt.pages_checked.length,5);

    const second=await login('second@firm.in');
    await second.goto(url+'/admin/source-review');
    await second.getByText('2007 INSC 29 · [2007] 1 SCR 774',{exact:true}).waitFor();
    await second.locator('li').filter({hasText:'2007 INSC 29'}).getByRole('link',{name:'Open review packet'}).click();
    await second.getByText('Awaiting another independent review',{exact:true}).waitFor();
    assert.equal(await second.getByText('Your immutable receipt:',{exact:false}).count(),0);
    await second.locator('input[name=checks][value=independent]').check();
    await second.locator('input[name=outcome][value=hold]').check();
    await second.getByLabel('Held reason (choose only if held)').selectOption('context');
    await second.getByRole('button',{name:'Record my independent review'}).click();
    await second.getByText('Held: independent reviews reported a concern',{exact:true}).waitFor();
    await page.reload();
    await page.getByText('Held: independent reviews reported a concern',{exact:true}).waitFor();
    assert.equal(await page.getByText('Your immutable receipt:',{exact:false}).count(),1);
    const member=await login('junior@firm.in');
    assert.equal((await member.goto(url+'/admin/source-review')).status(),404);
    assert.equal(blocked.length,1); // only explicitly clicked fictional court PDF
  } finally { await browser.close(); }
}
run().catch(e=>{console.error(e);process.exitCode=1});

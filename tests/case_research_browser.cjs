const assert=require('node:assert/strict');
const {chromium}=require('playwright');
async function run(){
  const root=process.argv[2],channel=process.env.CITENOTCH_CHROMIUM_CHANNEL;
  const browser=await chromium.launch(channel?{channel}:{});
  const external=[]; const errors=[];
  async function login(email){
    const context=await browser.newContext({viewport:{width:390,height:800}});
    await context.route('**/*',async route=>{const at=route.request().url(); if(at.startsWith(root+'/')) return route.continue(); external.push(at); return route.abort();});
    const page=await context.newPage();page.setDefaultTimeout(6000);page.on('pageerror',e=>errors.push(e.message));
    await page.goto(root+'/login');await page.getByLabel('Email').fill(email);await page.getByLabel('Password').fill(process.env.CITENOTCH_SMOKE_PASSWORD);await page.getByRole('button',{name:'Sign in',exact:true}).click();
    await page.getByRole('heading',{name:'Check citations in a brief',exact:true}).waitFor();return page;
  }
  const widths=[390,768,1024,1440];
  async function responsive(page){for(const width of widths){await page.setViewportSize({width,height:800});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,`overflow at ${width}`);}}
  try{
    const page=await login('junior@firm.in');
    await page.locator('.primary-nav').getByRole('link',{name:'Case research',exact:true}).click();
    await page.getByRole('heading',{name:'Case research',exact:true}).waitFor();
    await page.getByLabel('Query',{exact:true}).fill('natural justice hearing');
    await page.getByLabel('Court',{exact:true}).selectOption('Supreme Court of India');
    await page.getByLabel('Decision year (optional)').fill('2026');
    await page.getByRole('button',{name:'Search',exact:true}).click();
    await page.getByRole('heading',{name:'Fixture Linked Ltd v. Fixture Party'}).waitFor();
    await responsive(page);
    await page.getByRole('link',{name:'Open exact extracted passage'}).click();
    await page.getByRole('heading',{name:'Located extracted passage'}).waitFor();
    assert.match(await page.locator('#located-extract blockquote').innerText(),/reasonable opportunity for hearing follows the rule of natural justice/);
    await page.goBack();await page.getByRole('heading',{name:'Fixture Linked Ltd v. Fixture Party'}).waitFor();
    const first=page.locator('li').filter({has:page.getByRole('heading',{name:'Fixture Linked Ltd v. Fixture Party'})});
    await first.getByRole('button',{name:'Save citation',exact:true}).click();
    await page.getByRole('heading',{name:'My citation shortlist (1/20)'}).waitFor();
    assert.equal(await page.getByLabel('Query',{exact:true}).inputValue(),'natural justice hearing');
    assert.equal(await page.getByLabel('Decision year (optional)').inputValue(),'2026');
    await page.getByLabel('Search by').selectOption('citation');await page.getByLabel('Query',{exact:true}).fill('1952 INSC 13');await page.getByLabel('Court',{exact:true}).selectOption('');await page.getByLabel('Decision year (optional)').fill('');await page.getByRole('button',{name:'Search',exact:true}).click();
    await page.getByText('Historical metadata only',{exact:true}).waitFor();
    await page.getByRole('button',{name:'Save citation',exact:true}).click();
    await page.getByRole('heading',{name:'My citation shortlist (2/20)'}).waitFor();
    await responsive(page);
    const second=await login('boss@firm.in');await second.locator('.primary-nav').getByRole('link',{name:'Case research',exact:true}).click();
    await second.getByRole('heading',{name:'My citation shortlist (0/20)'}).waitFor();
    await second.goto(root+'/?research=1');await second.getByRole('heading',{name:'My citation shortlist (0/20)'}).waitFor();
    await page.getByRole('link',{name:'Check shortlist citations',exact:true}).click();
    assert.equal(await page.getByLabel('Brief text',{exact:true}).inputValue(),'2026 INSC 22.\n1952 INSC 13.');
    await page.getByRole('button',{name:'Check brief',exact:true}).click();
    await page.getByRole('heading',{name:'Citation findings',exact:true}).waitFor();
    assert.match(await page.locator('#out').innerText(),/2026 INSC 22/);
    assert.match(await page.locator('#out').innerText(),/1952 INSC 13/);
    await page.locator('.primary-nav').getByRole('link',{name:'Case research',exact:true}).click();
    await page.getByRole('heading',{name:'My citation shortlist (2/20)'}).waitFor();
    await page.locator('#research-shortlist').getByRole('button',{name:'Remove',exact:true}).first().click();
    await page.getByRole('heading',{name:'My citation shortlist (1/20)'}).waitFor();
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
  }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1});

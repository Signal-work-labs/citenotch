const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const url=process.argv[2];
const mockOffice=`
window.Office={
  HostType:{Word:'Word'},AsyncResultStatus:{Succeeded:'succeeded'},CoercionType:{Text:'text'},FileType:{Text:'text'},
  onReady(cb){cb({host:'Word'});},
  context:{document:{
    getSelectedDataAsync(type,cb){cb({status:'succeeded',value:'The fictional record contains evidence for this test. Fictional Alder v. Cedar, 2025 INSC 1111.'});},
    getFileAsync(type,options,cb){
      cb({status:'succeeded',value:{size:120,sliceCount:1,
        getSliceAsync(i,callback){callback({status:'succeeded',value:{data:'Fictional Alder v. Cedar, 2025 INSC 1111.'}});},
        closeAsync(callback){window.closedMockFile=true;callback();}
      }});
    }
  }}
};`;
async function run(){
  const browser=await chromium.launch(process.env.CITENOTCH_CHROMIUM_CHANNEL?{channel:process.env.CITENOTCH_CHROMIUM_CHANNEL}:{});
  try {
    const owner=await browser.newPage();
    await owner.goto(url+'/login');
    await owner.getByLabel('Email').fill('viewer@example.test');
    await owner.getByLabel('Password').fill(process.env.CITENOTCH_SMOKE_PASSWORD);
    await owner.getByRole('button',{name:'Sign in',exact:true}).click();
    await owner.goto(url+'/word/setup');
    await owner.getByRole('button',{name:'Generate a one-use verification code'}).click();
    const code=await owner.locator('#word-code').inputValue();
    assert.equal(code.length,43);
    const context=await browser.newContext({viewport:{width:390,height:800}});
    const pane=await context.newPage();
    const errors=[];let checks=0;
    pane.on('pageerror',e=>errors.push(e.message));
    // Simulate Office itself; no real document, Office account or Microsoft network.
    await pane.route('https://officeapis.public.onecdn.static.microsoft/1/office.js',route=>route.fulfill({status:200,contentType:'application/javascript',body:mockOffice}));
    await pane.route(url+'/word/check',async route=>{
      checks++;
      const headers=route.request().headers();
      assert.equal(headers.cookie,undefined);
      // Local HTTP harness simulates the configured HTTPS install origin; server
      // separately rejects mismatched real origins in test_word_addin.py.
      const response=await route.fetch({headers:{...headers,origin:'https://citenotch.example.test','sec-fetch-site':'same-origin'}});
      assert.equal(response.status(),200, await response.text());
      await route.fulfill({response});
    });
    await pane.goto(url+'/word/pane');
    await pane.getByRole('button',{name:'Read document text'}).click();
    assert.match(await pane.locator('#draft').inputValue(),/2025 INSC 1111/);
    assert.equal(await pane.evaluate(()=>window.closedMockFile),true);
    await pane.getByRole('button',{name:'Read selection'}).click();
    assert.match(await pane.locator('#draft').inputValue(),/The fictional record/);
    assert.equal(checks,0);
    await pane.locator('#pair-code').fill(code);
    await pane.getByRole('button',{name:'Check displayed text'}).click();
    try { await pane.getByRole('heading',{name:'Citation findings'}).waitFor({timeout:6000}); } catch (e) { console.error('Pane status:',await pane.locator('#status').innerText());throw e; }
    assert.equal(checks,1);
    assert.equal(await pane.locator('#pair-code').inputValue(),'');
    assert.match(await pane.locator('#findings').innerText(),/2025 INSC 1111/);
    assert.deepEqual(errors,[]);
    await context.close();
  } finally {await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});

const {chromium}=require("playwright");
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
 const page=await browser.newPage({viewport:{width:1440,height:1000}});
 const errors=[]
 page.on('pageerror',e=>errors.push(e.message))
 page.on('response',r=>{if(r.status()>=400)errors.push(r.url()+' '+r.status())})
 await page.goto('http://127.0.0.1:8765/',{waitUntil:'networkidle'})
 await page.waitForSelector('video',{timeout:10000})
 await page.locator('video').evaluate(async v=>{await v.play();v.currentTime=4;v.pause()})
 await page.waitForTimeout(500)
 await page.screenshot({path:'data/run/dashboard.png',fullPage:true})
 await page.locator('select').first().selectOption('hsv')
 await page.locator('.examples button').first().click()
 await page.waitForSelector('.result',{timeout:60000})
 console.log(await page.locator('.result').innerText())
 await page.getByText('模型对比',{exact:true}).click()
 await page.locator('select:visible').first().selectOption('overlap')
 await page.waitForTimeout(700)
 console.log(await page.locator('tbody:visible tr').last().innerText())
 await page.screenshot({path:'data/run/comparison.png',fullPage:true})
 await page.getByText('数据回放',{exact:true}).click()
 await page.getByText('刷新统计',{exact:false}).click()
 await page.waitForTimeout(700)
 await page.locator('#auxiliary-catalog tbody tr.best').waitFor()
 const auxiliary = await page.request.get(new URL('/api/auxiliary', page.url()).href)
 const catalog = await auxiliary.json()
 const displayedRows = await page.locator('#auxiliary-catalog tbody tr').count()
 if(catalog.source !== 'MySQL' || displayedRows !== catalog.rows.length) {
   throw Error('The web page is missing the MySQL auxiliary catalog.')
 }
 console.log('Auxiliary catalog rows:', displayedRows)
 await page.screenshot({path:'data/run/windows.png',fullPage:true})
 await page.setViewportSize({width:390,height:844})
 for(const button of await page.locator('nav button').all()){
   await button.click();await page.waitForTimeout(300)
   if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))errors.push('mobile overflow')
 }
 if(errors.length)throw Error(errors.join(';'))
 console.log('Web smoke passed')
 } finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})

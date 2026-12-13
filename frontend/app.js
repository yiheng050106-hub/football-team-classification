const {createApp,nextTick}=Vue
async function get(name){
 const r=await fetch('/api/'+name)
 if(!r.ok)throw Error('无法加载 '+name+'，请检查数据准备步骤')
 return await r.json()
}
const plots={}
createApp({
 data:()=>({tab:0,tabs:['视频分析','模型对比','数据回放'],titles:['足球球队分类','分类效果对比','数据与回放统计'],
 names:{original:'原配色 HSV 投票',hsv:'本场 HSV 规则',logistic:'HSV + 逻辑回归',mobile:'MobileNetV3-Small',augmented:'MobileNetV3 + 增强',spatial:'增强 + 空间加权'},
 scenes:{all:'全部测试图',small:'远景小目标',overlap:'球员框重叠',side:'侧身抽查',dim:'模拟暗光',bright:'模拟强光',occlusion:'模拟遮挡'},
 notes:{all:'同场不同片段测试，原配色投票只用作迁移参照。',small:'原始球员框高度低于 40 像素。',overlap:'其他框覆盖本框至少 15%，仅作遮挡代理。',side:'人工目检选出的 32 个疑似侧身样本，仅作抽查。',dim:'亮度乘以 0.55。',bright:'亮度乘以 1.45 再加 12。',occlusion:'用灰色覆盖左侧约三分之一。'},
 ready:false,error:'',overlay:'team',visible:0,scene:'all',caseType:'miss',preview:'',prediction:null,status:'',quality:{},metrics:{},cases:{},tracks:{},windows:{},batch:{},auxiliary:{rows:[]}}),
 computed:{
 stats(){let q=this.quality,m=this.metrics.models;return [['有效样本',q.total.toLocaleString(),q.clips+' 个片段'],['测试图像',q.split.test.toLocaleString(),'2 个独立片段'],['改进模型准确率',this.pct(m.spatial.accuracy),'Macro-F1  '+m.spatial.macro_f1.toFixed(4)],['较本场 HSV 提升','+'+((m.spatial.accuracy-m.hsv.accuracy)*100).toFixed(2),'个百分点']]},
 groups(){const a={};for(const r of this.windows.rows){let k=r.source+r.start_sec;let g=a[k]??={clip:r.source.split('_').at(-2),t:r.start_sec,a:0,b:0,low:0};g[r.team?'b':'a']+=r.observations;g.low+=r.uncertain}return Object.values(a)}
 },
 async mounted(){
 try{[this.quality,this.metrics,this.tracks,this.cases,this.windows,this.batch,this.auxiliary]=await Promise.all(['overview','models','tracks','cases','windows','batch','auxiliary'].map(get));this.ready=true;await nextTick();this.draw()
 window.addEventListener('resize',()=>Object.values(plots).forEach(x=>x.resize()))
 }catch(e){this.error=e.message}},
 methods:{
 team:n=>n?'B 队':'A 队',pct:n=>(n*100).toFixed(2)+'%',
 score(k){let m=this.metrics.models[k];return this.scene==='all'?m:m.slices[this.scene]},
 count(k,t){return this.batch.rows.find(x=>x.team===t&&x.split===k)?.n||0},
 async change(t){this.tab=t;if(t)this.$refs.video.pause();await nextTick();this.charts()},
 async refresh(){[this.windows,this.batch,this.auxiliary]=await Promise.all(['windows','batch','auxiliary'].map(get));this.charts()},
 charts(){if(!this.tab)return;const key=this.tab===1?'compare':'windowChart';const chart=plots[key]??=echarts.init(this.$refs[key]);chart.resize()
 const compare=key==='compare',rows=this.groups
 const x=compare?Object.values(this.names):rows.map(g=>g.clip+'s / '+g.t+'s')
 const series=compare?[{name:'准确率',data:Object.keys(this.names).map(k=>+(this.score(k).accuracy*100).toFixed(2))},{name:'Macro-F1 × 100',data:Object.keys(this.names).map(k=>+(this.score(k).macro_f1*100).toFixed(2))}]:[{name:'A 队',data:rows.map(g=>g.a)},{name:'B 队',data:rows.map(g=>g.b)}]
 chart.setOption({color:['#158368','#739fe7'],grid:{left:42,right:12,top:50,bottom:74},legend:{top:2},tooltip:{trigger:'axis'},xAxis:{type:'category',data:x,axisLabel:{interval:0,rotate:window.innerWidth<900?35:12,fontSize:11}},yAxis:{type:'value',max:compare?100:undefined,splitLine:{lineStyle:{color:'#e7ece9'}}},series:series.map(s=>({...s,type:'bar',barMaxWidth:42,itemStyle:{borderRadius:[5,5,0,0]}}))},true)},
 animate(){this.draw();if(!this.$refs.video.paused&&!this.$refs.video.ended)requestAnimationFrame(this.animate)},
 draw(){let v=this.$refs.video;if(!v)return;let ctx=this.$refs.canvas.getContext('2d'),rows=this.tracks.frames[Math.min(this.tracks.frames.length-1,Math.floor(v.currentTime*this.tracks.fps))]||[]
 this.visible=rows.length;ctx.clearRect(0,0,1280,720);if(this.overlay==='none')return
 for(const r of rows){const t=r[this.overlay];ctx.strokeStyle=ctx.fillStyle=t?'#7dd7ff':'#b8ff82';ctx.lineWidth=2;ctx.strokeRect(r.x,r.y,r.w,r.h);ctx.fillRect(r.x,r.y-19,48,19);ctx.fillStyle='#0d2624';ctx.font='bold 14px Arial';ctx.fillText((t?'B ':'A ')+r.id,r.x+4,r.y-5)}},
 async sample(id){let url='/api/crop/'+id;await this.infer(await(await fetch(url)).blob())},
 upload(e){if(e.target.files[0])this.infer(e.target.files[0])},
 async infer(file){if(this.preview)URL.revokeObjectURL(this.preview);this.preview=URL.createObjectURL(file);this.status='正在识别…';this.prediction=null
 try{let r=await fetch('/api/classify',{method:'POST',body:file});let d=await r.json();if(!r.ok)throw Error(d.detail);this.prediction=d}catch(e){this.status=e.message}}
 }
}).mount('#app')

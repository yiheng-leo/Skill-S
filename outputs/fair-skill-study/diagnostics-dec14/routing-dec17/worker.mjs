import {readFileSync} from 'node:fs';
import {WASI} from 'node:wasi';
import {createInterface} from 'node:readline';
const module=await WebAssembly.compile(readFileSync(new URL('../../../../work/wasmtools/python312.wasm', import.meta.url)));
// One fresh WASI instance for each batch, retaining only the compiled runtime.
for await(const line of createInterface({input:process.stdin,crlfDelay:Infinity})){
const job=JSON.parse(line);
const results=[];
for(const arg of job.cases){
  const wasi=new WASI({version:'preview1',args:['python','-I','-S','-c',job.harness,arg],env:{},preopens:{},returnOnExit:true});
  const imports=wasi.getImportObject();
  let instance, length=0, output=[];
  imports.wasi_snapshot_preview1.fd_write=(fd, vectors, count, written)=>{
    if(fd!==1 && fd!==2)return 8;
    const memory=instance.exports.memory.buffer;
    const view=new DataView(memory);
    let total=0;
    for(let i=0;i<count;i++){
      const p=view.getUint32(vectors+8*i,true), n=view.getUint32(vectors+8*i+4,true);
      if(fd===1 && length+n>65536)throw new Error("stdout cap");
      if(fd===1){output.push(Buffer.from(new Uint8Array(memory,p,n)));length+=n;}
      total+=n;
    }
    view.setUint32(written,total,true);
    return 0;
  };
  try{
    instance=await WebAssembly.instantiate(module,imports);
    const rc=wasi.start(instance);
    if(rc!==0) throw new Error("WASI exit "+rc);
    const result=JSON.parse(Buffer.concat(output).toString('utf8').trim().split('\n').at(-1));
    results.push(result);
  }catch(err){results.push({error:String(err).slice(0,300)});}
}
process.stdout.write(JSON.stringify(results)+'\n');
}

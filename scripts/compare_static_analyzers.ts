import { analyzeDexBuffer } from '../src/lib/security/dexAnalyzer';
function dexString(value:string):Buffer {
 const bytes=Buffer.from(value,'utf8');
 const header=Buffer.alloc(116);
 header.write('dex\n035\0',0,'binary');
 header.writeUInt32LE(1,56); header.writeUInt32LE(112,60); header.writeUInt32LE(116,112);
 return Buffer.concat([header,Buffer.from([bytes.length]),bytes,Buffer.from([0])]);
}
const cases=[
 {id:'benign_literal',value:'TrustAllCerts'},
 {id:'typed_validator',value:'Lsample/CertificatePolicy;'}
];
console.log(JSON.stringify(cases.map(c=>({id:c.id,tls_string_indicator:analyzeDexBuffer(dexString(c.value)).insecureTrustManagers.length>0}))));

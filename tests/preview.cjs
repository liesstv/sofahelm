// Execute the preview's actual event handlers with only the DOM surface they use.
const {readFileSync}=require("node:fs"), vm=require("node:vm"), assert=require("node:assert/strict");
const nodes = {}, element=()=>({style:{},children:[],append(x){this.children.push(x)},replaceChildren(){this.children=[]}});
const document={getElementById:id=>nodes[id]??=element(),createElement:element,querySelectorAll:()=>[]};
const script=readFileSync("docs/Wireframes.html","utf8").split("<script>")[1].split("</script>")[0];
vm.runInNewContext(script+`
function type(value){el('phrase').value=value;el('phrase').oninput();act('Send')}
type('blocked');assert.equal(s.app,'Home');assert.equal(s.text,'')
openTile(5);type('niñez');assert.equal(s.text,'niñez')
act('Home');openTile(5);assert.equal(s.text,'')
act('Dictate');choose(1);act('Send');assert.equal(s.text,'')
openTile(5);act('Dictate');act('Cancel');act('Send');assert.equal(s.text,'')
act('Dictate');act('Send');assert.equal(s.text,'La reina de las lágrimas')
act('Back');assert.equal(s.text,'')
`,{document,assert});

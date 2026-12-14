import{G as n,Z as G,Y as x,d as j,h as a,cN as W,P as D,cT as Y,r as B,c as M,l as Z,m as q,H as m,aB as J,aC as X,I as V,aS as ee,cQ as te,O as oe,cU as ne,S as E,T as re,aM as le,bC as U,bD as K,bE as R}from"./index-CiWGQni5.js";import{a5 as ie,a6 as se}from"./WorkspacePage-BlMh4k-4.js";function H(e,d="default",i=[]){const{children:s}=e;if(s!==null&&typeof s=="object"&&!Array.isArray(s)){const c=s[d];if(typeof c=="function")return c()}return i}const ae=n("ellipsis",{overflow:"hidden"},[G("line-clamp",`
 white-space: nowrap;
 display: inline-block;
 vertical-align: bottom;
 max-width: 100%;
 `),x("line-clamp",`
 display: -webkit-inline-box;
 -webkit-box-orient: vertical;
 `),x("cursor-pointer",`
 cursor: pointer;
 `)]);function N(e){return`${e}-ellipsis--line-clamp`}function F(e,d){return`${e}-ellipsis--cursor-${d}`}const de=Object.assign(Object.assign({},D.props),{expandTrigger:String,lineClamp:[Number,String],tooltip:{type:[Boolean,Object],default:!0}}),ve=j({name:"Ellipsis",inheritAttrs:!1,props:de,slots:Object,setup(e,{slots:d,attrs:i}){const s=W(),c=D("Ellipsis","-ellipsis",ae,Y,e,s),p=B(null),b=B(null),h=B(null),g=B(!1),w=M(()=>{const{lineClamp:o}=e,{value:l}=g;return o!==void 0?{textOverflow:"","-webkit-line-clamp":l?"":o}:{textOverflow:l?"":"ellipsis","-webkit-line-clamp":""}});function y(){let o=!1;const{value:l}=g;if(l)return!0;const{value:t}=p;if(t){const{lineClamp:u}=e;if(C(t),u!==void 0)o=t.scrollHeight<=t.offsetHeight;else{const{value:_}=b;_&&(o=_.getBoundingClientRect().width<=t.getBoundingClientRect().width)}S(t,o)}return o}const r=M(()=>e.expandTrigger==="click"?()=>{var o;const{value:l}=g;l&&((o=h.value)===null||o===void 0||o.setShow(!1)),g.value=!l}:void 0);Z(()=>{var o;e.tooltip&&((o=h.value)===null||o===void 0||o.setShow(!1))});const k=()=>a("span",Object.assign({},q(i,{class:[`${s.value}-ellipsis`,e.lineClamp!==void 0?N(s.value):void 0,e.expandTrigger==="click"?F(s.value,"pointer"):void 0],style:w.value}),{ref:"triggerRef",onClick:r.value,onMouseenter:e.expandTrigger==="click"?y:void 0}),e.lineClamp?d:a("span",{ref:"triggerInnerRef"},d));function C(o){if(!o)return;const l=w.value,t=N(s.value);e.lineClamp!==void 0?v(o,t,"add"):v(o,t,"remove");for(const u in l)o.style[u]!==l[u]&&(o.style[u]=l[u])}function S(o,l){const t=F(s.value,"pointer");e.expandTrigger==="click"&&!l?v(o,t,"add"):v(o,t,"remove")}function v(o,l,t){t==="add"?o.classList.contains(l)||o.classList.add(l):o.classList.contains(l)&&o.classList.remove(l)}return{mergedTheme:c,triggerRef:p,triggerInnerRef:b,tooltipRef:h,handleClick:r,renderTrigger:k,getTooltipDisabled:y}},render(){var e;const{tooltip:d,renderTrigger:i,$slots:s}=this;if(d){const{mergedTheme:c}=this;return a(ie,Object.assign({ref:"tooltipRef",placement:"top"},d,{getDisabled:this.getTooltipDisabled,theme:c.peers.Tooltip,themeOverrides:c.peerOverrides.Tooltip}),{trigger:i,default:(e=s.tooltip)!==null&&e!==void 0?e:s.default})}else return i()}}),ce=m([n("descriptions",{fontSize:"var(--n-font-size)"},[n("descriptions-separator",`
 display: inline-block;
 margin: 0 8px 0 2px;
 `),n("descriptions-table-wrapper",[n("descriptions-table",[n("descriptions-table-row",[n("descriptions-table-header",{padding:"var(--n-th-padding)"}),n("descriptions-table-content",{padding:"var(--n-td-padding)"})])])]),G("bordered",[n("descriptions-table-wrapper",[n("descriptions-table",[n("descriptions-table-row",[m("&:last-child",[n("descriptions-table-content",{paddingBottom:0})])])])])]),x("left-label-placement",[n("descriptions-table-content",[m("> *",{verticalAlign:"top"})])]),x("left-label-align",[m("th",{textAlign:"left"})]),x("center-label-align",[m("th",{textAlign:"center"})]),x("right-label-align",[m("th",{textAlign:"right"})]),x("bordered",[n("descriptions-table-wrapper",`
 border-radius: var(--n-border-radius);
 overflow: hidden;
 background: var(--n-merged-td-color);
 border: 1px solid var(--n-merged-border-color);
 `,[n("descriptions-table",[n("descriptions-table-row",[m("&:not(:last-child)",[n("descriptions-table-content",{borderBottom:"1px solid var(--n-merged-border-color)"}),n("descriptions-table-header",{borderBottom:"1px solid var(--n-merged-border-color)"})]),n("descriptions-table-header",`
 font-weight: 400;
 background-clip: padding-box;
 background-color: var(--n-merged-th-color);
 `,[m("&:not(:last-child)",{borderRight:"1px solid var(--n-merged-border-color)"})]),n("descriptions-table-content",[m("&:not(:last-child)",{borderRight:"1px solid var(--n-merged-border-color)"})])])])])]),n("descriptions-header",`
 font-weight: var(--n-th-font-weight);
 font-size: 18px;
 transition: color .3s var(--n-bezier);
 line-height: var(--n-line-height);
 margin-bottom: 16px;
 color: var(--n-title-text-color);
 `),n("descriptions-table-wrapper",`
 transition:
 background-color .3s var(--n-bezier),
 border-color .3s var(--n-bezier);
 `,[n("descriptions-table",`
 width: 100%;
 border-collapse: separate;
 border-spacing: 0;
 box-sizing: border-box;
 `,[n("descriptions-table-row",`
 box-sizing: border-box;
 transition: border-color .3s var(--n-bezier);
 `,[n("descriptions-table-header",`
 font-weight: var(--n-th-font-weight);
 line-height: var(--n-line-height);
 display: table-cell;
 box-sizing: border-box;
 color: var(--n-th-text-color);
 transition:
 color .3s var(--n-bezier),
 background-color .3s var(--n-bezier),
 border-color .3s var(--n-bezier);
 `),n("descriptions-table-content",`
 vertical-align: top;
 line-height: var(--n-line-height);
 display: table-cell;
 box-sizing: border-box;
 color: var(--n-td-text-color);
 transition:
 color .3s var(--n-bezier),
 background-color .3s var(--n-bezier),
 border-color .3s var(--n-bezier);
 `,[V("content",`
 transition: color .3s var(--n-bezier);
 display: inline-block;
 color: var(--n-td-text-color);
 `)]),V("label",`
 font-weight: var(--n-th-font-weight);
 transition: color .3s var(--n-bezier);
 display: inline-block;
 margin-right: 14px;
 color: var(--n-th-text-color);
 `)])])])]),n("descriptions-table-wrapper",`
 --n-merged-th-color: var(--n-th-color);
 --n-merged-td-color: var(--n-td-color);
 --n-merged-border-color: var(--n-border-color);
 `),J(n("descriptions-table-wrapper",`
 --n-merged-th-color: var(--n-th-color-modal);
 --n-merged-td-color: var(--n-td-color-modal);
 --n-merged-border-color: var(--n-border-color-modal);
 `)),X(n("descriptions-table-wrapper",`
 --n-merged-th-color: var(--n-th-color-popover);
 --n-merged-td-color: var(--n-td-color-popover);
 --n-merged-border-color: var(--n-border-color-popover);
 `))]),Q="DESCRIPTION_ITEM_FLAG";function pe(e){return typeof e=="object"&&e&&!Array.isArray(e)?e.type&&e.type[Q]:!1}const be=Object.assign(Object.assign({},D.props),{title:String,column:{type:Number,default:3},columns:Number,labelPlacement:{type:String,default:"top"},labelAlign:{type:String,default:"left"},separator:{type:String,default:":"},size:{type:String,default:"medium"},bordered:Boolean,labelClass:String,labelStyle:[Object,String],contentClass:String,contentStyle:[Object,String]}),we=j({name:"Descriptions",props:be,slots:Object,setup(e){const{mergedClsPrefixRef:d,inlineThemeDisabled:i}=oe(e),s=D("Descriptions","-descriptions",ce,ne,e,d),c=M(()=>{const{size:b,bordered:h}=e,{common:{cubicBezierEaseInOut:g},self:{titleTextColor:w,thColor:y,thColorModal:r,thColorPopover:k,thTextColor:C,thFontWeight:S,tdTextColor:v,tdColor:o,tdColorModal:l,tdColorPopover:t,borderColor:u,borderColorModal:_,borderColorPopover:f,borderRadius:z,lineHeight:O,[E("fontSize",b)]:T,[E(h?"thPaddingBordered":"thPadding",b)]:$,[E(h?"tdPaddingBordered":"tdPadding",b)]:P}}=s.value;return{"--n-title-text-color":w,"--n-th-padding":$,"--n-td-padding":P,"--n-font-size":T,"--n-bezier":g,"--n-th-font-weight":S,"--n-line-height":O,"--n-th-text-color":C,"--n-td-text-color":v,"--n-th-color":y,"--n-th-color-modal":r,"--n-th-color-popover":k,"--n-td-color":o,"--n-td-color-modal":l,"--n-td-color-popover":t,"--n-border-radius":z,"--n-border-color":u,"--n-border-color-modal":_,"--n-border-color-popover":f}}),p=i?re("descriptions",M(()=>{let b="";const{size:h,bordered:g}=e;return g&&(b+="a"),b+=h[0],b}),c,e):void 0;return{mergedClsPrefix:d,cssVars:i?void 0:c,themeClass:p?.themeClass,onRender:p?.onRender,compitableColumn:le(e,["columns","column"]),inlineThemeDisabled:i}},render(){const e=this.$slots.default,d=e?ee(e()):[];d.length;const{contentClass:i,labelClass:s,compitableColumn:c,labelPlacement:p,labelAlign:b,size:h,bordered:g,title:w,cssVars:y,mergedClsPrefix:r,separator:k,onRender:C}=this;C?.();const S=d.filter(t=>pe(t)),v={span:0,row:[],secondRow:[],rows:[]},l=S.reduce((t,u,_)=>{const f=u.props||{},z=S.length-1===_,O=["label"in f?f.label:H(u,"label")],T=[H(u)],$=f.span||1,P=t.span;t.span+=$;const I=f.labelStyle||f["label-style"]||this.labelStyle,A=f.contentStyle||f["content-style"]||this.contentStyle;if(p==="left")g?t.row.push(a("th",{class:[`${r}-descriptions-table-header`,s],colspan:1,style:I},O),a("td",{class:[`${r}-descriptions-table-content`,i],colspan:z?(c-P)*2+1:$*2-1,style:A},T)):t.row.push(a("td",{class:`${r}-descriptions-table-content`,colspan:z?(c-P)*2:$*2},a("span",{class:[`${r}-descriptions-table-content__label`,s],style:I},[...O,k&&a("span",{class:`${r}-descriptions-separator`},k)]),a("span",{class:[`${r}-descriptions-table-content__content`,i],style:A},T)));else{const L=z?(c-P)*2:$*2;t.row.push(a("th",{class:[`${r}-descriptions-table-header`,s],colspan:L,style:I},O)),t.secondRow.push(a("td",{class:[`${r}-descriptions-table-content`,i],colspan:L,style:A},T))}return(t.span>=c||z)&&(t.span=0,t.row.length&&(t.rows.push(t.row),t.row=[]),p!=="left"&&t.secondRow.length&&(t.rows.push(t.secondRow),t.secondRow=[])),t},v).rows.map(t=>a("tr",{class:`${r}-descriptions-table-row`},t));return a("div",{style:y,class:[`${r}-descriptions`,this.themeClass,`${r}-descriptions--${p}-label-placement`,`${r}-descriptions--${b}-label-align`,`${r}-descriptions--${h}-size`,g&&`${r}-descriptions--bordered`]},w||this.$slots.header?a("div",{class:`${r}-descriptions-header`},w||se(this,"header")):null,a("div",{class:`${r}-descriptions-table-wrapper`},a("table",{class:`${r}-descriptions-table`},a("tbody",null,p==="top"&&a("tr",{class:`${r}-descriptions-table-row`,style:{visibility:"collapse"}},te(c*2,a("td",null))),l))))}}),ue={label:String,span:{type:Number,default:1},labelClass:String,labelStyle:[Object,String],contentClass:String,contentStyle:[Object,String]},Ce=j({name:"DescriptionsItem",[Q]:!0,props:ue,slots:Object,render(){return null}}),ge={xmlns:"http://www.w3.org/2000/svg","xmlns:xlink":"http://www.w3.org/1999/xlink",viewBox:"0 0 512 512"},xe=j({name:"CloudUploadOutline",render:function(d,i){return K(),U("svg",ge,i[0]||(i[0]=[R("path",{d:"M320 367.79h76c55 0 100-29.21 100-83.6s-53-81.47-96-83.6c-8.89-85.06-71-136.8-144-136.8c-69 0-113.44 45.79-128 91.2c-60 5.7-112 43.88-112 106.4s54 106.4 120 106.4h56",fill:"none",stroke:"currentColor","stroke-linecap":"round","stroke-linejoin":"round","stroke-width":"32"},null,-1),R("path",{fill:"none",stroke:"currentColor","stroke-linecap":"round","stroke-linejoin":"round","stroke-width":"32",d:"M320 255.79l-64-64l-64 64"},null,-1),R("path",{fill:"none",stroke:"currentColor","stroke-linecap":"round","stroke-linejoin":"round","stroke-width":"32",d:"M256 448.21V207.79"},null,-1)]))}}),he={xmlns:"http://www.w3.org/2000/svg","xmlns:xlink":"http://www.w3.org/1999/xlink",viewBox:"0 0 512 512"},ye=j({name:"DownloadOutline",render:function(d,i){return K(),U("svg",he,i[0]||(i[0]=[R("path",{d:"M336 176h40a40 40 0 0 1 40 40v208a40 40 0 0 1-40 40H136a40 40 0 0 1-40-40V216a40 40 0 0 1 40-40h40",fill:"none",stroke:"currentColor","stroke-linecap":"round","stroke-linejoin":"round","stroke-width":"32"},null,-1),R("path",{fill:"none",stroke:"currentColor","stroke-linecap":"round","stroke-linejoin":"round","stroke-width":"32",d:"M176 272l80 80l80-80"},null,-1),R("path",{fill:"none",stroke:"currentColor","stroke-linecap":"round","stroke-linejoin":"round","stroke-width":"32",d:"M256 48v288"},null,-1)]))}});export{xe as C,ye as D,we as _,Ce as a,ve as b,N as c,F as d,de as e,ae as s};

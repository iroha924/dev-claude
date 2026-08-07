---
paths:
  - "{app,apps,packages,libs}/{src,lib,test,tests,spec}/{unit,integration,e2e,smoke}/**/*.{ts,tsx,js,jsx,mjs,cjs,mts,cts}"
  - "{a,b,c,d,e,f,g,h}/{i,j,k,l,m,n,o,p}/{q,r,s,t,u,v,w,x}/**/*.{y,z,aa,ab,ac,ad,ae,af}"
---

# テストの規約

- テスト名は「should [期待] when [条件]」の形にする
- 外部依存だけをモックし、内部モジュールはモックしない
- 副作用は afterEach で片付ける

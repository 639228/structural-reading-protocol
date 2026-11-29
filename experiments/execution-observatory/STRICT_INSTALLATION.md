# 認可供給の手順案 / Authorized verification

一般のmock導入とは別に、所有者から公開revisionの認可目録と期待値、信頼側のbootstrap・release_view・fixed_supplyの控えと期待値を受領する。未認可cloneのプログラムから認可を始めない。短い非共有clone・別workspace・新規出力領域を使う。固定材料とそのアンカー、保存runとその独立proofアンカーの配布可否は個別に扱う。

Before invoking the trusted bootstrap, verify its bytes using the independent receipt. Supply the release entry, release manifest and anchor, supplier and its hash, authorized bundle and material anchor, source checkout, workspace and output. Retain diagnostics on refusal and stop before starting consumers. A later proof replay requires the preserved final-proof anchor and explicit source/proof maps in a fresh process. A Release checksum alone does not authorize any of these inputs.

Windows strictでは全子孫終了、供給解除、物理撤収を別々に記録する。終了確認不能時は隔離した資源を保全する。公開候補全体のroleが成立するまではstrictの実行成功を表示しない。

// 화면이 그려지기 전에 저장된 밝기를 적용한다 (깜빡임 방지)
(function () {
  try {
    var t = localStorage.getItem('gdd-theme');
    if (t === 'light' || t === 'dark') document.documentElement.dataset.theme = t;
  } catch (e) { /* 저장소를 못 쓰는 환경이면 시스템 설정을 따른다 */ }
})();

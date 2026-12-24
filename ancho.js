// Pulso Macro: que cada página llene la pantalla en monitores grandes (pedido del dueño 24/12/2026).
// Hasta 1280 px de ancho no cambia nada (celulares, tablets, notebooks chicas). Más allá, agranda las letras y los cuadros:
//   --z  / --zi  = agrandado de la página principal y su inverso (para lo que ya ocupa toda la pantalla, como el Monitor)
//   --wm         = ancho máximo del contenido, medido ya agrandado
//   --zn / --zni = agrandado de las páginas angostas (juegos, indicadores, resumen diario)
(function () {
  var r = document.documentElement, ok = 'currentCSSZoom' in Element.prototype;   // navegadores viejos: solo se ensancha
  function f() {
    var w = window.innerWidth, h = window.innerHeight, g = Math.max(1, w / 1280),
      z = ok ? Math.max(1, Math.min(1 + (g - 1) * .6, h / 560)) : 1, n = ok ? Math.max(1, Math.min(g, h / 600)) : 1, s = r.style;
    z = Math.round(z * 1000) / 1000; n = Math.round(n * 1000) / 1000;
    s.setProperty('--z', z); s.setProperty('--zi', 1 / z); s.setProperty('--zn', n); s.setProperty('--zni', 1 / n);
    s.setProperty('--wm', (w <= 1280 ? 1180 : Math.max(1180, Math.round(w * .94 / z))) + 'px');
  }
  f(); addEventListener('resize', f);
})();

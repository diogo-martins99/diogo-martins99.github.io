// Looping clips (formerly GIFs) load only when they come near the screen, and pause when
// they leave it. Visitors who ask for reduced motion get the poster and a play button.
(function () {
	var videos = document.querySelectorAll('video.lazy-video[data-src]');
	if (!videos.length) return;
	var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

	function load(v) {
		if (v.src) return;
		v.src = v.getAttribute('data-src');
		if (reduce) { v.controls = true; return; }
		var p = v.play();
		if (p && p.catch) p.catch(function () { v.controls = true; });
	}

	if (!('IntersectionObserver' in window)) {
		Array.prototype.forEach.call(videos, load);
		return;
	}

	var io = new IntersectionObserver(function (entries) {
		entries.forEach(function (e) {
			var v = e.target;
			if (e.isIntersecting) {
				if (!v.src) load(v);
				else if (!reduce && v.paused && !v.controls) v.play().catch(function () {});
			} else if (v.src && !v.paused) {
				v.pause();
			}
		});
	}, { rootMargin: '300px 0px' });

	Array.prototype.forEach.call(videos, function (v) { io.observe(v); });
})();

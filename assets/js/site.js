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

// Gallery lightbox: links marked data-lightbox open their full-size image in a <dialog>.
// Without JavaScript, or without <dialog> support, the link simply opens the image.
(function () {
	var dlg = document.getElementById('lightbox');
	var links = Array.prototype.slice.call(document.querySelectorAll('a[data-lightbox]'));
	if (!dlg || !links.length || typeof dlg.showModal !== 'function') return;
	var img = dlg.querySelector('img');
	var current = 0;

	function show(i) {
		current = (i + links.length) % links.length;
		var thumb = links[current].querySelector('img');
		img.src = links[current].getAttribute('href');
		img.alt = thumb ? thumb.alt : '';
	}

	links.forEach(function (a, i) {
		a.addEventListener('click', function (e) {
			e.preventDefault();
			show(i);
			dlg.showModal();
		});
	});
	dlg.querySelector('.lb-close').addEventListener('click', function () { dlg.close(); });
	dlg.querySelector('.lb-prev').addEventListener('click', function () { show(current - 1); });
	dlg.querySelector('.lb-next').addEventListener('click', function () { show(current + 1); });
	dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
	dlg.addEventListener('keydown', function (e) {
		if (e.key === 'ArrowLeft') show(current - 1);
		if (e.key === 'ArrowRight') show(current + 1);
	});
	dlg.addEventListener('close', function () { img.removeAttribute('src'); });
})();

// Project tiles with a clip play it while hovered or focused, so the home page stays light.
(function () {
	if (!window.matchMedia || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
	if (!window.matchMedia('(hover: hover)').matches) return;
	Array.prototype.forEach.call(document.querySelectorAll('video.hover-loop'), function (v) {
		var card = v.closest('a');
		function on() {
			if (!v.src) v.src = v.getAttribute('data-src');
			var p = v.play();
			if (p && p.catch) p.catch(function () {});
			v.classList.add('on');
		}
		function off() { v.pause(); v.classList.remove('on'); }
		card.addEventListener('mouseenter', on); card.addEventListener('focus', on);
		card.addEventListener('mouseleave', off); card.addEventListener('blur', off);
	});
})();

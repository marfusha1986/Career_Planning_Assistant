(function () {
  function sikEtiketMetni(label) {
    if (!label) return '';
    var span = label.querySelector('span');
    return (span ? span.textContent : label.textContent || '').trim();
  }

  function cozumDetayiYaz(detayEl, etiketBaslik, metin) {
    detayEl.textContent = '';
    var strong = document.createElement('strong');
    strong.textContent = etiketBaslik + ' ';
    detayEl.appendChild(strong);
    detayEl.appendChild(document.createTextNode(metin));
  }

  function anlikSayacGuncelle() {
    var pill = document.getElementById('canli_anlik_ozet');
    if (!pill) return;
    var kartlar = document.querySelectorAll('article.soru-kart[data-anlik-cozum="1"]');
    var d = 0;
    var y = 0;
    kartlar.forEach(function (k) {
      if (k.classList.contains('sonuc-dogru')) d += 1;
      else if (k.classList.contains('sonuc-yanlis')) y += 1;
    });
    pill.textContent = 'Anlık: ' + d + 'D • ' + y + 'Y';
  }

  function soruyuAnlikDegerlendir(kart, seciliInput) {
    var sonucKutu = kart.querySelector('.anlik-sonuc-kutusu');
    var durumEl = kart.querySelector('.anlik-durum-satir');
    var detayEl = kart.querySelector('.anlik-cozum-detay');
    var sikLabellar = kart.querySelectorAll('.sik-label');

    kart.classList.remove('sonuc-dogru', 'sonuc-yanlis');
    sikLabellar.forEach(function (lbl) {
      lbl.classList.remove('sik-dogru', 'sik-yanlis');
    });

    if (!seciliInput || !seciliInput.value || seciliInput.value === 'BOS') {
      if (sonucKutu) sonucKutu.classList.add('hidden-block');
      if (durumEl) durumEl.textContent = '';
      if (detayEl) detayEl.textContent = '';
      anlikSayacGuncelle();
      return;
    }

    var secim = seciliInput.value.trim().toUpperCase();
    var dogruHarf = (kart.dataset.dogru || 'A').trim().toUpperCase();
    var aciklama = (kart.dataset.aciklama || '').trim();

    var seciliLabel = seciliInput.closest('.sik-label');
    var dogruLabel = null;
    sikLabellar.forEach(function (lbl) {
      var inp = lbl.querySelector('input[type="radio"]');
      if (inp && (inp.value || '').trim().toUpperCase() === dogruHarf) {
        dogruLabel = lbl;
      }
    });

    var dogruSikMetni = sikEtiketMetni(dogruLabel) || (dogruHarf + ')');
    var seciliSikMetni = sikEtiketMetni(seciliLabel) || secim;
    var dogruMu = secim === dogruHarf;

    if (dogruMu) {
      kart.classList.add('sonuc-dogru');
      if (seciliLabel) seciliLabel.classList.add('sik-dogru');
      if (durumEl) {
        durumEl.className = 'anlik-durum-satir anlik-durum-dogru';
        durumEl.textContent = '✓ Doğru! Seçtiğin ' + secim + ' şıkkı doğru cevaptır.';
      }
      if (detayEl) {
        cozumDetayiYaz(
          detayEl,
          'Çözüm:',
          aciklama || ('Doğru seçenek ' + dogruSikMetni + '.')
        );
      }
    } else {
      kart.classList.add('sonuc-yanlis');
      if (seciliLabel) seciliLabel.classList.add('sik-yanlis');
      if (dogruLabel) dogruLabel.classList.add('sik-dogru');
      if (durumEl) {
        durumEl.className = 'anlik-durum-satir anlik-durum-yanlis';
        durumEl.textContent = '✕ Yanlış! Senin cevabın: ' + secim + ' • Doğru cevap: ' + dogruHarf;
      }
      if (detayEl) {
        var hataOzeti = 'Seçtiğin (' + seciliSikMetni + ') hatalı; doğru cevap ' + dogruSikMetni + '.';
        cozumDetayiYaz(
          detayEl,
          'Hatayı Nerede Yaptın / Çözüm:',
          aciklama ? (aciklama + ' (' + hataOzeti + ')') : hataOzeti
        );
      }
    }

    if (sonucKutu) sonucKutu.classList.remove('hidden-block');
    anlikSayacGuncelle();
  }

  function anlikSoruCozumBaslat() {
    var kartlar = document.querySelectorAll('article.soru-kart[data-anlik-cozum="1"]');
    if (!kartlar.length) return;
    kartlar.forEach(function (kart) {
      var radios = kart.querySelectorAll('input[type="radio"]');
      radios.forEach(function (r) {
        r.addEventListener('change', function () {
          if (r.checked) {
            soruyuAnlikDegerlendir(kart, r);
          }
        });
      });
    });
    anlikSayacGuncelle();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', anlikSoruCozumBaslat);
  } else {
    anlikSoruCozumBaslat();
  }
})();

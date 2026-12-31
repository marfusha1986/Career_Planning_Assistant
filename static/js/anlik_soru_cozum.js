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

  function kilitliSecimiKoru(kart) {
    var kilitliDeger = (kart.dataset.kilitliCevap || '').trim().toUpperCase();
    var radios = kart.querySelectorAll('input[type="radio"]');
    radios.forEach(function (inp) {
      if (kilitliDeger) {
        inp.checked = (inp.value || '').trim().toUpperCase() === kilitliDeger;
      }
      inp.disabled = true;
    });
  }

  function soruyuKilitle(kart, seciliInput) {
    var secim = (seciliInput.value || '').trim().toUpperCase();
    kart.dataset.kilitli = '1';
    kart.dataset.kilitliCevap = secim;
    kart.classList.add('soru-kilitli');

    // Disabled radio alanları form POST verisine dahil edilmediği için seçimi gizli input ile koru
    var gizli = kart.querySelector('input[type="hidden"][data-kilitli-input="1"]');
    if (!gizli) {
      gizli = document.createElement('input');
      gizli.type = 'hidden';
      gizli.dataset.kilitliInput = '1';
      gizli.name = seciliInput.name;
      kart.appendChild(gizli);
    }
    gizli.value = seciliInput.value;

    kart.querySelectorAll('.sik-label').forEach(function (lbl) {
      lbl.classList.add('sik-kilitli');
    });
    kilitliSecimiKoru(kart);
  }

  function sunucuyaCevapKilitle(kart, secim) {
    if (typeof fetch !== 'function') return;
    var form = kart.closest ? kart.closest('form') : null;
    if (!form || !form.querySelector) return;
    var pkInp = form.querySelector('input[name="paket_anahtar"]');
    var paketAnahtar = pkInp ? (pkInp.value || '').trim() : '';
    var soruNo = (kart.dataset.soruNo || '').trim();
    if (!paketAnahtar || !soruNo) return;

    fetch('/api/ogrenci-soru-cevap-kilitle', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      keepalive: true,
      body: JSON.stringify({
        paket_anahtar: paketAnahtar,
        soru_no: soruNo,
        secim: secim,
      }),
    })
      .then(function (r) {
        return r.ok ? r.json() : null;
      })
      .then(function (veri) {
        if (!veri || !veri.ok || !veri.kilitli_secim) return;
        var sunucuSecim = String(veri.kilitli_secim).trim().toUpperCase();
        if (sunucuSecim && sunucuSecim !== secim) {
          var hedef = null;
          kart.querySelectorAll('input[type="radio"]').forEach(function (inp) {
            if ((inp.value || '').trim().toUpperCase() === sunucuSecim) {
              hedef = inp;
            }
          });
          if (hedef) {
            kart.dataset.kilitli = '0';
            hedef.checked = true;
            soruyuAnlikDegerlendir(kart, hedef, false);
          }
        }
      })
      .catch(function () {});
  }

  function soruyuAnlikDegerlendir(kart, seciliInput, sunucuyaGonder) {
    if (kart.dataset.kilitli === '1') {
      kilitliSecimiKoru(kart);
      return;
    }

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
        durumEl.textContent =
          '✕ Yanlış! Senin cevabın: ' +
          secim +
          ' • Doğru cevap: ' +
          dogruHarf +
          ' (Yanlış olarak kilitlendi, değiştirilemez)';
      }
      if (detayEl) {
        var hataOzeti =
          'Seçtiğin (' +
          seciliSikMetni +
          ') hatalı; doğru cevap ' +
          dogruSikMetni +
          '. Bu soru yanlış olarak kilitlendi ve sonradan düzeltilemez.';
        cozumDetayiYaz(
          detayEl,
          'Hatayı Nerede Yaptın / Çözüm:',
          aciklama ? (aciklama + ' (' + hataOzeti + ')') : hataOzeti
        );
      }
    }

    soruyuKilitle(kart, seciliInput);
    if (sunucuyaGonder !== false) {
      sunucuyaCevapKilitle(kart, secim);
    }
    if (sonucKutu) sonucKutu.classList.remove('hidden-block');
    anlikSayacGuncelle();
  }

  function anlikSoruCozumBaslat() {
    var kartlar = document.querySelectorAll('article.soru-kart[data-anlik-cozum="1"]');
    if (!kartlar.length) return;
    kartlar.forEach(function (kart) {
      var kilitliBaslangic = (kart.dataset.kilitliSecim || '').trim().toUpperCase();
      if (kilitliBaslangic && kilitliBaslangic !== 'BOS') {
        var hedef = null;
        kart.querySelectorAll('input[type="radio"]').forEach(function (inp) {
          if ((inp.value || '').trim().toUpperCase() === kilitliBaslangic) {
            hedef = inp;
          }
        });
        if (hedef) {
          hedef.checked = true;
          soruyuAnlikDegerlendir(kart, hedef, false);
        }
      }

      var radios = kart.querySelectorAll('input[type="radio"]');
      radios.forEach(function (r) {
        r.addEventListener(
          'click',
          function (e) {
            if (kart.dataset.kilitli === '1') {
              e.preventDefault();
              e.stopPropagation();
              kilitliSecimiKoru(kart);
            }
          },
          true
        );
        r.addEventListener(
          'change',
          function (e) {
            if (kart.dataset.kilitli === '1') {
              e.preventDefault();
              e.stopImmediatePropagation();
              kilitliSecimiKoru(kart);
              return;
            }
            if (r.checked) {
              soruyuAnlikDegerlendir(kart, r, true);
            }
          },
          true
        );
      });
    });
    anlikSayacGuncelle();
    if (typeof window.canliKonuIlerlemeGuncelle === 'function') {
      window.canliKonuIlerlemeGuncelle();
    }
    if (typeof window.canliDenemeIlerlemeGuncelle === 'function') {
      window.canliDenemeIlerlemeGuncelle();
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', anlikSoruCozumBaslat);
  } else {
    anlikSoruCozumBaslat();
  }
})();

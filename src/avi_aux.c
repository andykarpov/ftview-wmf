// Дополнительный банк кода (страница 11 WMF, avi_aux.h): шаблон команд кадра
// с HUD и клиент плеера звука ESP32 (esp.c) с его кольцом. Раньше шаблон
// строил сам видеобанк; вынесен, чтобы освободить там место под звук ESP.

#include "avi_aux.h"
#include "esp.h"
#include "esp.c"

__at (AUX_HUD) u32 hud_cmd[AUX_HUD_SIZE / 4];

u16 hud_ty;
void hud_time(u16 x, u16 seconds)
{
  ft_Number(x, hud_ty, 26, FT_OPT_RIGHTX, seconds / 60);
  ft_Text(x, hud_ty, 26, 0, ":");
  ft_Number(x + 9, hud_ty, 26, 2, seconds % 60);
}

// Команды кадра с HUD собираются один раз (и при смене паузы или видимости
// панели) шаблоном. На кадр видеобанк меняет четыре слова: адрес картинки,
// положение полосы, минуты и секунды.
void hud_build(HUD_SHARED *p)
{
  u16 sw = p->scr_w, sh = p->scr_h;
  hud_ty = sh - 38;
  ft_ccmd_start(hud_cmd);
  ft_Dlstart(); ft_Clear(1, 1, 1);
  p->i_addr = ft_ccmdp + 1;
  ft_SetBitmap(0, FT_RGB565, p->width, p->height);
  ft_BitmapSize(FT_BILINEAR, FT_BORDER, FT_BORDER, p->view.w, p->view.h);
  ft_BitmapTransformA(p->view.ta);
  ft_BitmapTransformE(p->view.te);
  ft_Begin(FT_BITMAPS);
  ft_Vertex2ii((sw - p->view.w) / 2, (sh - p->view.h) / 2, 0, 0);
  if (p->want & 4)
  {
    // Виджеты/шрифт не должны наследовать матрицу масштабирования видео.
    ft_BitmapTransformA(256); ft_BitmapTransformE(256);
    // Полоса прокрутки и текст — поверх кадра, на полупрозрачной тёмной
    // полосе: белый текст читается и на светлой картинке.
    ft_ColorRGB(0, 0, 0); ft_ColorA(160);
    ft_Begin(FT_RECTS);
    ft_Vertex2f(0, (hud_ty - 30) << 4); ft_Vertex2f((sw - 1) << 4, (sh - 1) << 4);
    ft_ColorA(255);
    ft_ColorRGB(255, 255, 255);
    p->i_prog = ft_ccmdp + 3;
    ft_Progress(24, hud_ty - 22, sw - 48, 12, FT_OPT_FLAT, 0, p->bar);
    p->i_min = ft_ccmdp + 3;
    ft_Number(80, hud_ty, 26, FT_OPT_RIGHTX, 0);
    ft_Text(80, hud_ty, 26, 0, ":");
    p->i_sec = ft_ccmdp + 3;
    ft_Number(89, hud_ty, 26, 2, 0);
    hud_time(sw - 44, p->total);
    // Куда идёт звук. PCM8 без GS — номер этапа, на котором не загрузился
    // его драйвер (gs_stage: 1 — карты нет, 2..5 — ответ ПЗУ или драйвера).
    // Узкий экран (640: режимы 0..2 и 10): полная подсказка шрифтом 26 —
    // 408 точек, до текущего времени слева ~11. Там подсказка короткая
    // (236), а метка звука — в строке времени, слева от длительности.
    if (p->sound)
    {
      u16 x = sw < 800 ? sw - 68 : sw - 36;
      u16 y = sw < 800 ? hud_ty : hud_ty + 18;
      ft_Text(x, y, 26, FT_OPT_RIGHTX,
              p->sound == 3 ? "ESP" : p->sound == 2 ? "GS" : "FT812 GS");
      if (p->sound == 1) ft_Number(x + 4, y, 26, 0, p->stage);
    }
    ft_Text(sw >> 1, hud_ty, 26, FT_OPT_CENTERX,
            sw < 800 ?
              ((p->want & 3) == 2 ? "Paused: Space | Left/Right | Enter | Esc" :
                                    "Space | Left/Right | Home | Enter | Esc") :
              ((p->want & 3) == 2 ? "Paused: Space play | Left/Right seek | Enter list | Esc exit" :
                                    "Space pause | Left/Right seek | Home restart | Enter list | Esc exit"));
  }
  ft_Display(); ft_ccmd(FT_CCMD_SWAP);
  p->len = ft_ccmdp << 2;
}

void far_entry(u8 *p)
{
  if (*p == HUD_OP_BUILD) hud_build((HUD_SHARED*)p);
  else esp_entry((ESP_SHARED*)p);
}

// WC входит только в банк изображений (#8000); эти имена нужны шлюзам crt0.s.
void main() __naked
{
  __asm
    ret
  __endasm;
}

void main_dispatch()
{
}

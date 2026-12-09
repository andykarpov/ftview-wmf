#pragma once
// Дополнительный банк кода (страница 11 WMF): то, на что в видеобанке не
// хватает места. Вызов — far_call(AUX_PAGE, блок) из видеобанка; первый байт
// блока — операция. Шлюз не переносит кадр #BFE0..#BFF1, поэтому всё, что
// нужно банку (размер экрана, этап GS), приходит в блоке.

#include "avi_shared.h"

#define AUX_PAGE 11

// Шаблон команд кадра с HUD (avi_draw видеобанка): банк строит его в своей
// странице с AUX_HUD, видеобанк копирует его в hud_cmd через окно #C000
// (страница 11 там — с адреса AUX_HUD + #4000).
#define AUX_HUD 0xB800
#define AUX_HUD_SIZE 384

#define HUD_OP_BUILD 0x50

typedef struct
{
  u8 op;              // HUD_OP_BUILD
  u8 want;            // hud_want(): avi_paused + 1, бит 2 — панель видна
  u8 sound;           // 0 — без звука, 1 — FT812 (с этапом GS), 2 — GS, 3 — ESP
  u8 stage;           // этап отказа драйвера GS (ft_state >> 2 & 7)
  u16 scr_w, scr_h;   // экран режима
  u16 width, height;  // кадр ролика
  LIST_VIEW view;     // кадр на экране режима
  u16 bar, total;     // делений полосы, длительность в секундах
  // выход: длина шаблона в байтах и номера слов, которые меняются на кадр
  u16 len, i_addr, i_prog, i_min, i_sec;
} HUD_SHARED;

// Хвост первой страницы буфера: за LIST_FAR (#FE00) и до AVI_FAR (#FF00).
#define HUD_FAR ((HUD_SHARED*)0xFE40)

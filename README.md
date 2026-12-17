# Mitutoyo 인디케이터 리눅스 읽기 도구

Mitutoyo 디지매틱 인디케이터 값을 **USB-ITN 케이블**로 우분투 PC에서 읽는 도구입니다. 미쓰도요 공식 프로그램(USB-ITPAK)이 윈도우 전용이라 대신 만들었습니다.

- 큰 숫자 창에 측정값을 실시간으로 표시 (초당 약 5회)
- 버튼 하나로 시간에 따른 측정값을 CSV 파일로 기록
- 터미널에서 값 읽기, CSV 저장

## 확인한 환경

| 항목 | 모델 |
|---|---|
| 인디케이터 | Mitutoyo 543-781-10 |
| 케이블 | Mitutoyo 06AFM480F (USB-ITN, USB ID `0fe7:4001`) |
| PC | Ubuntu 24.04, Python 3.12, pyusb 1.2.1 |

USB-ITN 케이블을 쓰는 다른 디지매틱 측정기에서도 동작할 가능성이 높지만, 시험해 보지는 않았습니다.

## 처음 한 번 설정

1. 코드 받기
   ```bash
   git clone https://github.com/jihyunkim-git/mitutoyo-usbitn-linux.git
   cd mitutoyo-usbitn-linux
   ```
2. 필요한 패키지 설치 (pyusb, 창 표시용 tkinter)
   ```bash
   sudo apt install python3-usb python3-tk
   ```
3. 관리자 권한 없이 케이블을 쓸 수 있게 udev 규칙 추가
   ```bash
   echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="0fe7", ATTRS{idProduct}=="4001", MODE="0660", GROUP="plugdev"' | sudo tee /etc/udev/rules.d/99-mitutoyo-usbitn.rules
   sudo udevadm control --reload-rules
   ```
4. 내 계정이 `plugdev` 그룹에 있는지 확인합니다. `groups` 결과에 `plugdev`가 없으면 아래 명령 후 로그아웃했다가 다시 로그인합니다.
   ```bash
   sudo usermod -aG plugdev $USER
   ```
5. 케이블을 PC에서 뽑았다가 다시 꽂습니다.

설정이 됐는지 확인하려면 `lsusb | grep 0fe7`에 `Mitutoyo USB-ITN`이 보이는지 봅니다.

## 사용법

### 측정 창 (큰 숫자 + 기록)

```bash
python3 mitutoyo_gui.py
```

- **초록 숫자**: 현재 측정값. 초당 약 5번 갱신됩니다.
- **회색 숫자**: 값이 갱신되지 않는 상태(인디케이터 꺼짐, 케이블 빠짐 등). 아래 줄에 이유가 나옵니다. 케이블을 다시 꽂으면 자동으로 다시 연결합니다.
- **● 기록 시작 / ■ 기록 정지**: 누르는 동안의 모든 측정값을 `data/` 폴더에 CSV 파일로 저장합니다. 파일 이름은 `mitutoyo_20261217_182811.csv`처럼 기록을 시작한 날짜와 시각입니다. 누를 때마다 새 파일이 생깁니다.

CSV 파일 형식 (엑셀, LibreOffice에서 바로 열림):

```
time,elapsed_s,value_mm
2026-12-17T18:28:11.270,0.170,0.00
2026-12-17T18:28:11.462,0.362,0.03
```

| 열 | 뜻 |
|---|---|
| `time` | 값을 받은 실제 시각 (밀리초까지) |
| `elapsed_s` | 기록 시작 버튼을 누른 뒤 지난 시간(초). 시간-값 그래프용 |
| `value_mm` | 측정값. 인디케이터가 보내는 소수 자릿수 그대로 |

값은 받는 즉시 파일에 쓰기 때문에 프로그램이 갑자기 꺼져도 그때까지의 값은 남습니다. 기록 중에 창을 닫아도 파일은 정상 저장됩니다.

### 터미널에서 읽기

```bash
python3 mitutoyo_read.py                         # 1번 읽기
python3 mitutoyo_read.py -n 0 -i 0               # 최대 속도로 계속 읽기 (Ctrl+C로 종료)
python3 mitutoyo_read.py -n 100 --csv out.csv    # 100번 읽고 CSV로 저장
python3 mitutoyo_read.py --raw                   # 케이블의 원래 응답도 같이 표시 (문제 확인용)
```

| 옵션 | 뜻 | 기본값 |
|---|---|---|
| `-n` | 읽을 횟수. 0이면 Ctrl+C까지 계속 | 1 |
| `-i` | 읽기 사이 쉬는 시간(초) | 0.5 |
| `--csv 파일` | 값을 CSV로도 저장 (`time,value,raw` 열) | 없음 |
| `--raw` | 케이블 응답 원문 표시 | 꺼짐 |

## 알아둘 점

- **속도 한계는 초당 약 5회입니다.** 케이블이 값 하나를 약 0.18초마다 줄 수 있어서, 프로그램을 고쳐도 이보다 빨라지지 않습니다. 미쓰도요 자료에도 USB-ITN은 값 하나에 0.2~0.3초가 걸린다고 나와 있습니다.
- **프로그램이 실행 중일 때는 케이블의 DATA 버튼이 동작하지 않습니다.** 프로그램을 끄면 다시 키보드처럼 값을 입력합니다. 돌아오지 않으면 케이블을 다시 꽂으세요.
- **케이블은 한 번에 프로그램 하나만 쓸 수 있습니다.** 측정 창이 열려 있을 때 다른 프로그램을 실행하면 `Resource busy` 오류가 납니다.
- 화면 단위는 mm로 표시합니다. 인디케이터를 inch 모드로 쓰면 숫자는 inch 값입니다.

## 문제 해결

| 메시지 | 확인할 것 |
|---|---|
| `USB-ITN 케이블을 찾을 수 없음` | 케이블이 PC에 꽂혀 있는지 (`lsusb \| grep 0fe7`) |
| `USB 장치 접근 권한 없음` | 설정 3~5단계 (udev 규칙, plugdev 그룹, 케이블 다시 꽂기) |
| `응답 없음` | 인디케이터 전원, 케이블이 인디케이터에 꽂혀 있는지 |
| `No module named 'usb'` / `'tkinter'` | 설정 2단계 패키지 설치 |
| `Resource busy` | 케이블을 쓰는 다른 프로그램(측정 창 등)이 열려 있는지 |

## 동작 원리

USB-ITN 케이블은 PC에 꽂으면 키보드로 인식되고, DATA 버튼을 누르면 값을 글자로 칩니다. 이 도구는 키보드 대신 PC가 직접 값을 요청합니다.

1. 리눅스 키보드 드라이버에서 케이블을 떼고, 제어 전송(`wValue 0xA5A5`)으로 케이블의 명령 모드를 켭니다.
2. `1\r`을 보내면 `01A+00000.00\r` 형식으로 값이 옵니다.
3. 다음 값이 준비되기 전에 요청하면 `918`(준비 안 됨)이 옵니다. 이때는 0.02초 뒤 다시 요청합니다.
4. 프로그램을 끝낼 때 케이블을 키보드 드라이버에 돌려줍니다.

통신 방식은 [rabryan/pytuyo](https://github.com/rabryan/pytuyo)(MIT 라이선스)를 참고해 다시 작성했습니다.

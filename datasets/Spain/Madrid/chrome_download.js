// Chạy trong Console của Chrome khi đang mở https://datos.madrid.es/ (danh sách lấy từ official_download_list.csv).
(async () => {
  const FILES = [
    {"save_as":"docs/historico_estructura.pdf","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-81-transporte-ptomedida-historico/download/estructura_ds_contenido_trafico_historico.pdf","bytes":991314},
    {"save_as":"docs/ubicacion_estructura.pdf","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-186-intensidad-trafico/download/informacionubicacionpuntosmedida.pdf","bytes":248517},
    {"save_as":"historico/2022_01.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-82-transporte-ptomedida-historico-zip/download/208627-82-transporte-ptomedida-historico-zip.zip","bytes":79049088},
    {"save_as":"historico/2022_10.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-101-transporte-ptomedida-historico-zip/download/208627-101-transporte-ptomedida-historico-zip.zip","bytes":78923290},
    {"save_as":"historico/2022_11.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-10-transporte-ptomedida-historico-zip/download/208627-10-transporte-ptomedida-historico-zip.zip","bytes":76596016},
    {"save_as":"historico/2022_12.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-0-transporte-ptomedida-historico-zip/download/208627-0-transporte-ptomedida-historico-zip.zip","bytes":79348668},
    {"save_as":"historico/2022_02.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-68-transporte-ptomedida-historico-zip/download/208627-68-transporte-ptomedida-historico-zip.zip","bytes":68498471},
    {"save_as":"historico/2022_03.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-124-transporte-ptomedida-historico-zip/download/208627-124-transporte-ptomedida-historico-zip.zip","bytes":75101887},
    {"save_as":"historico/2022_04.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-83-transporte-ptomedida-historico-zip/download/208627-83-transporte-ptomedida-historico-zip.zip","bytes":71538758},
    {"save_as":"historico/2022_05.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-50-transporte-ptomedida-historico-zip/download/208627-50-transporte-ptomedida-historico-zip.zip","bytes":74729155},
    {"save_as":"historico/2022_06.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-137-transporte-ptomedida-historico-zip/download/208627-137-transporte-ptomedida-historico-zip.zip","bytes":71973599},
    {"save_as":"historico/2022_07.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-114-transporte-ptomedida-historico-zip/download/208627-114-transporte-ptomedida-historico-zip.zip","bytes":73082151},
    {"save_as":"historico/2022_08.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-102-transporte-ptomedida-historico-zip/download/208627-102-transporte-ptomedida-historico-zip.zip","bytes":69493042},
    {"save_as":"historico/2022_09.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-24-transporte-ptomedida-historico-zip/download/208627-24-transporte-ptomedida-historico-zip.zip","bytes":76420018},
    {"save_as":"historico/2023_01.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-74-transporte-ptomedida-historico-zip/download/208627-74-transporte-ptomedida-historico-zip.zip","bytes":80574979},
    {"save_as":"historico/2023_10.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-84-transporte-ptomedida-historico-zip/download/208627-84-transporte-ptomedida-historico-zip.zip","bytes":82839150},
    {"save_as":"historico/2023_11.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-125-transporte-ptomedida-historico-zip/download/208627-125-transporte-ptomedida-historico-zip.zip","bytes":81652175},
    {"save_as":"historico/2023_12.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-2-transporte-ptomedida-historico-zip/download/208627-2-transporte-ptomedida-historico-zip.zip","bytes":96229341},
    {"save_as":"historico/2023_02.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-138-transporte-ptomedida-historico-zip/download/208627-138-transporte-ptomedida-historico-zip.zip","bytes":73541095},
    {"save_as":"historico/2023_03.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-61-transporte-ptomedida-historico-zip/download/208627-61-transporte-ptomedida-historico-zip.zip","bytes":81551731},
    {"save_as":"historico/2023_04.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-55-transporte-ptomedida-historico-zip/download/208627-55-transporte-ptomedida-historico-zip.zip","bytes":78783575},
    {"save_as":"historico/2023_05.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-139-transporte-ptomedida-historico-zip/download/208627-139-transporte-ptomedida-historico-zip.zip","bytes":82853838},
    {"save_as":"historico/2023_06.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-140-transporte-ptomedida-historico-zip/download/208627-140-transporte-ptomedida-historico-zip.zip","bytes":80129057},
    {"save_as":"historico/2023_07.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-37-transporte-ptomedida-historico-zip/download/208627-37-transporte-ptomedida-historico-zip.zip","bytes":81170992},
    {"save_as":"historico/2023_08.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-30-transporte-ptomedida-historico-zip/download/208627-30-transporte-ptomedida-historico-zip.zip","bytes":77432956},
    {"save_as":"historico/2023_09.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-23-transporte-ptomedida-historico-zip/download/208627-23-transporte-ptomedida-historico-zip.zip","bytes":79919187},
    {"save_as":"historico/2024_01.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-141-transporte-ptomedida-historico-zip/download/208627-141-transporte-ptomedida-historico-zip.zip","bytes":84696327},
    {"save_as":"historico/2024_10.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-16-transporte-ptomedida-historico-zip/download/208627-16-transporte-ptomedida-historico-zip.zip","bytes":92070742},
    {"save_as":"historico/2024_11.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-9-transporte-ptomedida-historico-zip/download/208627-9-transporte-ptomedida-historico-zip.zip","bytes":88791574},
    {"save_as":"historico/2024_12.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-1-transporte-ptomedida-historico-zip/download/208627-1-transporte-ptomedida-historico-zip.zip","bytes":93722309},
    {"save_as":"historico/2024_02.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-67-transporte-ptomedida-historico-zip/download/208627-67-transporte-ptomedida-historico-zip.zip","bytes":79867231},
    {"save_as":"historico/2024_03.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-60-transporte-ptomedida-historico-zip/download/208627-60-transporte-ptomedida-historico-zip.zip","bytes":85161449},
    {"save_as":"historico/2024_04.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-54-transporte-ptomedida-historico-zip/download/208627-54-transporte-ptomedida-historico-zip.zip","bytes":83234952},
    {"save_as":"historico/2024_05.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-49-transporte-ptomedida-historico-zip/download/208627-49-transporte-ptomedida-historico-zip.zip","bytes":85452280},
    {"save_as":"historico/2024_06.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-43-transporte-ptomedida-historico-zip/download/208627-43-transporte-ptomedida-historico-zip.zip","bytes":82547303},
    {"save_as":"historico/2024_07.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-36-transporte-ptomedida-historico-zip/download/208627-36-transporte-ptomedida-historico-zip.zip","bytes":83759652},
    {"save_as":"historico/2024_08.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-29-transporte-ptomedida-historico-zip/download/208627-29-transporte-ptomedida-historico-zip.zip","bytes":80343465},
    {"save_as":"historico/2024_09.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-85-transporte-ptomedida-historico-zip/download/208627-85-transporte-ptomedida-historico-zip.zip","bytes":81007299},
    {"save_as":"historico/2025_01.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-73-transporte-ptomedida-historico-zip/download/208627-73-transporte-ptomedida-historico-zip.zip","bytes":93223315},
    {"save_as":"historico/2025_10.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-15-transporte-ptomedida-historico-zip/download/208627-15-transporte-ptomedida-historico-zip.zip","bytes":96237559},
    {"save_as":"historico/2025_11.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-100-transporte-ptomedida-historico-zip/download/208627-100-transporte-ptomedida-historico-zip.zip","bytes":92510027},
    {"save_as":"historico/2025_12.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-113-transporte-ptomedida-historico-zip/download/208627-113-transporte-ptomedida-historico-zip.zip","bytes":94505325},
    {"save_as":"historico/2025_02.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-103-transporte-ptomedida-historico-zip/download/208627-103-transporte-ptomedida-historico-zip.zip","bytes":84996341},
    {"save_as":"historico/2025_03.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-131-transporte-ptomedida-historico-zip/download/208627-131-transporte-ptomedida-historico-zip.zip","bytes":93815413},
    {"save_as":"historico/2025_04.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-86-transporte-ptomedida-historico-zip/download/208627-86-transporte-ptomedida-historico-zip.zip","bytes":84763515},
    {"save_as":"historico/2025_05.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-112-transporte-ptomedida-historico-zip/download/208627-112-transporte-ptomedida-historico-zip.zip","bytes":94732575},
    {"save_as":"historico/2025_06.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-42-transporte-ptomedida-historico-zip/download/208627-42-transporte-ptomedida-historico-zip.zip","bytes":91653323},
    {"save_as":"historico/2025_07.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-123-transporte-ptomedida-historico-zip/download/208627-123-transporte-ptomedida-historico-zip.zip","bytes":94405477},
    {"save_as":"historico/2025_08.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-98-transporte-ptomedida-historico-zip/download/208627-98-transporte-ptomedida-historico-zip.zip","bytes":90453440},
    {"save_as":"historico/2025_09.zip","url":"https://datos.madrid.es/dataset/208627-0-transporte-ptomedida-historico/resource/208627-130-transporte-ptomedida-historico-zip/download/208627-130-transporte-ptomedida-historico-zip.zip","bytes":91914182},
    {"save_as":"ubicacion/2022_01.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-246-intensidad-trafico-csv/download/202468-246-intensidad-trafico-csv.csv","bytes":633957},
    {"save_as":"ubicacion/2022_10.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-48-intensidad-trafico-csv/download/202468-48-intensidad-trafico-csv.csv","bytes":646478},
    {"save_as":"ubicacion/2022_11.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-279-intensidad-trafico-csv/download/202468-279-intensidad-trafico-csv.csv","bytes":647586},
    {"save_as":"ubicacion/2022_12.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-4-intensidad-trafico-csv/download/202468-4-intensidad-trafico-csv.csv","bytes":650507},
    {"save_as":"ubicacion/2022_02.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-233-intensidad-trafico-csv/download/202468-233-intensidad-trafico-csv.csv","bytes":638503},
    {"save_as":"ubicacion/2022_03.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-152-intensidad-trafico-csv/download/202468-152-intensidad-trafico-csv.csv","bytes":638677},
    {"save_as":"ubicacion/2022_04.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-135-intensidad-trafico-csv/download/202468-135-intensidad-trafico-csv.csv","bytes":639732},
    {"save_as":"ubicacion/2022_05.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-125-intensidad-trafico-csv/download/202468-125-intensidad-trafico-csv.csv","bytes":639709},
    {"save_as":"ubicacion/2022_06.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-265-intensidad-trafico-csv/download/202468-265-intensidad-trafico-csv.csv","bytes":640533},
    {"save_as":"ubicacion/2022_07.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-97-intensidad-trafico-csv/download/202468-97-intensidad-trafico-csv.csv","bytes":641710},
    {"save_as":"ubicacion/2022_08.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-195-intensidad-trafico-csv/download/202468-195-intensidad-trafico-csv.csv","bytes":644185},
    {"save_as":"ubicacion/2022_09.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-66-intensidad-trafico-csv/download/202468-66-intensidad-trafico-csv.csv","bytes":646357},
    {"save_as":"ubicacion/2023_01.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-268-intensidad-trafico-csv/download/202468-268-intensidad-trafico-csv.csv","bytes":653506},
    {"save_as":"ubicacion/2023_10.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-47-intensidad-trafico-csv/download/202468-47-intensidad-trafico-csv.csv","bytes":680924},
    {"save_as":"ubicacion/2023_11.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-28-intensidad-trafico-csv/download/202468-28-intensidad-trafico-csv.csv","bytes":681005},
    {"save_as":"ubicacion/2023_12.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-0-intensidad-trafico-csv/download/202468-0-intensidad-trafico-csv.csv","bytes":681125},
    {"save_as":"ubicacion/2023_02.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-242-intensidad-trafico-csv/download/202468-242-intensidad-trafico-csv.csv","bytes":653506},
    {"save_as":"ubicacion/2023_03.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-151-intensidad-trafico-csv/download/202468-151-intensidad-trafico-csv.csv","bytes":654002},
    {"save_as":"ubicacion/2023_04.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-136-intensidad-trafico-csv/download/202468-136-intensidad-trafico-csv.csv","bytes":657909},
    {"save_as":"ubicacion/2023_05.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-247-intensidad-trafico-csv/download/202468-247-intensidad-trafico-csv.csv","bytes":657907},
    {"save_as":"ubicacion/2023_06.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-197-intensidad-trafico-csv/download/202468-197-intensidad-trafico-csv.csv","bytes":658242},
    {"save_as":"ubicacion/2023_07.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-269-intensidad-trafico-csv/download/202468-269-intensidad-trafico-csv.csv","bytes":665942},
    {"save_as":"ubicacion/2023_08.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-236-intensidad-trafico-csv/download/202468-236-intensidad-trafico-csv.csv","bytes":669148},
    {"save_as":"ubicacion/2023_09.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-270-intensidad-trafico-csv/download/202468-270-intensidad-trafico-csv.csv","bytes":670055},
    {"save_as":"ubicacion/2024_01.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-175-intensidad-trafico-csv/download/202468-175-intensidad-trafico-csv.csv","bytes":683291},
    {"save_as":"ubicacion/2024_10.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-46-intensidad-trafico-csv/download/202468-46-intensidad-trafico-csv.csv","bytes":693842},
    {"save_as":"ubicacion/2024_11.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-27-intensidad-trafico-csv/download/202468-27-intensidad-trafico-csv.csv","bytes":696549},
    {"save_as":"ubicacion/2024_12.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-1-intensidad-trafico-csv/download/202468-1-intensidad-trafico-csv.csv","bytes":697557},
    {"save_as":"ubicacion/2024_02.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-229-intensidad-trafico-csv/download/202468-229-intensidad-trafico-csv.csv","bytes":683275},
    {"save_as":"ubicacion/2024_03.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-150-intensidad-trafico-csv/download/202468-150-intensidad-trafico-csv.csv","bytes":683659},
    {"save_as":"ubicacion/2024_04.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-211-intensidad-trafico-csv/download/202468-211-intensidad-trafico-csv.csv","bytes":684792},
    {"save_as":"ubicacion/2024_05.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-124-intensidad-trafico-csv/download/202468-124-intensidad-trafico-csv.csv","bytes":685254},
    {"save_as":"ubicacion/2024_06.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-109-intensidad-trafico-csv/download/202468-109-intensidad-trafico-csv.csv","bytes":685254},
    {"save_as":"ubicacion/2024_07.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-271-intensidad-trafico-csv/download/202468-271-intensidad-trafico-csv.csv","bytes":684824},
    {"save_as":"ubicacion/2024_08.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-86-intensidad-trafico-csv/download/202468-86-intensidad-trafico-csv.csv","bytes":684824},
    {"save_as":"ubicacion/2024_09.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-64-intensidad-trafico-csv/download/202468-64-intensidad-trafico-csv.csv","bytes":692516},
    {"save_as":"ubicacion/2025_01.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-174-intensidad-trafico-csv/download/202468-174-intensidad-trafico-csv.csv","bytes":697268},
    {"save_as":"ubicacion/2025_10.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-45-intensidad-trafico-csv/download/202468-45-intensidad-trafico-csv.csv","bytes":704846},
    {"save_as":"ubicacion/2025_11.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-26-intensidad-trafico-csv/download/202468-26-intensidad-trafico-csv.csv","bytes":705286},
    {"save_as":"ubicacion/2025_12.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-2-intensidad-trafico-csv/download/202468-2-intensidad-trafico-csv.csv","bytes":706391},
    {"save_as":"ubicacion/2025_02.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-164-intensidad-trafico-csv/download/202468-164-intensidad-trafico-csv.csv","bytes":696512},
    {"save_as":"ubicacion/2025_03.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-149-intensidad-trafico-csv/download/202468-149-intensidad-trafico-csv.csv","bytes":697603},
    {"save_as":"ubicacion/2025_04.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-134-intensidad-trafico-csv/download/202468-134-intensidad-trafico-csv.csv","bytes":699258},
    {"save_as":"ubicacion/2025_05.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-272-intensidad-trafico-csv/download/202468-272-intensidad-trafico-csv.csv","bytes":701598},
    {"save_as":"ubicacion/2025_06.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-231-intensidad-trafico-csv/download/202468-231-intensidad-trafico-csv.csv","bytes":703537},
    {"save_as":"ubicacion/2025_07.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-243-intensidad-trafico-csv/download/202468-243-intensidad-trafico-csv.csv","bytes":703807},
    {"save_as":"ubicacion/2025_08.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-85-intensidad-trafico-csv/download/202468-85-intensidad-trafico-csv.csv","bytes":704281},
    {"save_as":"ubicacion/2025_09.csv","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-65-intensidad-trafico-csv/download/202468-65-intensidad-trafico-csv.csv","bytes":704615},
    {"save_as":"ubicacion_shp/2022_01.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-193-intensidad-trafico-zip/download/202468-193-intensidad-trafico-zip.zip","bytes":846126},
    {"save_as":"ubicacion_shp/2022_02.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-263-intensidad-trafico-zip/download/202468-263-intensidad-trafico-zip.zip","bytes":850963},
    {"save_as":"ubicacion_shp/2022_03.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-209-intensidad-trafico-zip/download/202468-209-intensidad-trafico-zip.zip","bytes":854496},
    {"save_as":"ubicacion_shp/2022_04.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-146-intensidad-trafico-zip/download/202468-146-intensidad-trafico-zip.zip","bytes":864710},
    {"save_as":"ubicacion_shp/2022_05.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-194-intensidad-trafico-zip/download/202468-194-intensidad-trafico-zip.zip","bytes":856946},
    {"save_as":"ubicacion_shp/2022_06.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-217-intensidad-trafico-zip/download/202468-217-intensidad-trafico-zip.zip","bytes":853414},
    {"save_as":"ubicacion_shp/2022_07.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-106-intensidad-trafico-zip/download/202468-106-intensidad-trafico-zip.zip","bytes":857486},
    {"save_as":"ubicacion_shp/2022_08.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-266-intensidad-trafico-zip/download/202468-266-intensidad-trafico-zip.zip","bytes":860536},
    {"save_as":"ubicacion_shp/2022_09.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-267-intensidad-trafico-zip/download/202468-267-intensidad-trafico-zip.zip","bytes":863693},
    {"save_as":"ubicacion_shp/2022_10.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-63-intensidad-trafico-zip/download/202468-63-intensidad-trafico-zip.zip","bytes":858326},
    {"save_as":"ubicacion_shp/2022_11.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-41-intensidad-trafico-zip/download/202468-41-intensidad-trafico-zip.zip","bytes":865741},
    {"save_as":"ubicacion_shp/2022_12.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-21-intensidad-trafico-zip/download/202468-21-intensidad-trafico-zip.zip","bytes":865981},
    {"save_as":"ubicacion_shp/2023_01.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-280-intensidad-trafico-zip/download/202468-280-intensidad-trafico-zip.zip","bytes":864769},
    {"save_as":"ubicacion_shp/2023_02.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-172-intensidad-trafico-zip/download/202468-172-intensidad-trafico-zip.zip","bytes":864769},
    {"save_as":"ubicacion_shp/2023_03.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-218-intensidad-trafico-zip/download/202468-218-intensidad-trafico-zip.zip","bytes":840522},
    {"save_as":"ubicacion_shp/2023_04.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-145-intensidad-trafico-zip/download/202468-145-intensidad-trafico-zip.zip","bytes":841045},
    {"save_as":"ubicacion_shp/2023_05.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-133-intensidad-trafico-zip/download/202468-133-intensidad-trafico-zip.zip","bytes":848991},
    {"save_as":"ubicacion_shp/2023_06.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-120-intensidad-trafico-zip/download/202468-120-intensidad-trafico-zip.zip","bytes":853947},
    {"save_as":"ubicacion_shp/2023_07.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-105-intensidad-trafico-zip/download/202468-105-intensidad-trafico-zip.zip","bytes":876200},
    {"save_as":"ubicacion_shp/2023_08.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-198-intensidad-trafico-zip/download/202468-198-intensidad-trafico-zip.zip","bytes":882054},
    {"save_as":"ubicacion_shp/2023_09.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-82-intensidad-trafico-zip/download/202468-82-intensidad-trafico-zip.zip","bytes":874509},
    {"save_as":"ubicacion_shp/2023_10.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-58-intensidad-trafico-zip/download/202468-58-intensidad-trafico-zip.zip","bytes":889221},
    {"save_as":"ubicacion_shp/2023_11.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-282-intensidad-trafico-zip/download/202468-282-intensidad-trafico-zip.zip","bytes":904967},
    {"save_as":"ubicacion_shp/2023_12.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-255-intensidad-trafico-zip/download/202468-255-intensidad-trafico-zip.zip","bytes":896734},
    {"save_as":"ubicacion_shp/2024_01.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-181-intensidad-trafico-zip/download/202468-181-intensidad-trafico-zip.zip","bytes":887109},
    {"save_as":"ubicacion_shp/2024_02.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-210-intensidad-trafico-zip/download/202468-210-intensidad-trafico-zip.zip","bytes":874260},
    {"save_as":"ubicacion_shp/2024_03.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-160-intensidad-trafico-zip/download/202468-160-intensidad-trafico-zip.zip","bytes":903070},
    {"save_as":"ubicacion_shp/2024_04.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-144-intensidad-trafico-zip/download/202468-144-intensidad-trafico-zip.zip","bytes":892821},
    {"save_as":"ubicacion_shp/2024_05.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-132-intensidad-trafico-zip/download/202468-132-intensidad-trafico-zip.zip","bytes":900099},
    {"save_as":"ubicacion_shp/2024_06.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-119-intensidad-trafico-zip/download/202468-119-intensidad-trafico-zip.zip","bytes":900099},
    {"save_as":"ubicacion_shp/2024_08.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-93-intensidad-trafico-zip/download/202468-93-intensidad-trafico-zip.zip","bytes":853845},
    {"save_as":"ubicacion_shp/2024_09.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-78-intensidad-trafico-zip/download/202468-78-intensidad-trafico-zip.zip","bytes":785902},
    {"save_as":"ubicacion_shp/2024_10.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-60-intensidad-trafico-zip/download/202468-60-intensidad-trafico-zip.zip","bytes":912321},
    {"save_as":"ubicacion_shp/2024_11.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-40-intensidad-trafico-zip/download/202468-40-intensidad-trafico-zip.zip","bytes":858115},
    {"save_as":"ubicacion_shp/2024_12.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-20-intensidad-trafico-zip/download/202468-20-intensidad-trafico-zip.zip","bytes":862680},
    {"save_as":"ubicacion_shp/2025_01.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-182-intensidad-trafico-zip/download/202468-182-intensidad-trafico-zip.zip","bytes":901619},
    {"save_as":"ubicacion_shp/2025_02.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-171-intensidad-trafico-zip/download/202468-171-intensidad-trafico-zip.zip","bytes":874016},
    {"save_as":"ubicacion_shp/2025_03.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-200-intensidad-trafico-zip/download/202468-200-intensidad-trafico-zip.zip","bytes":859643},
    {"save_as":"ubicacion_shp/2025_04.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-256-intensidad-trafico-zip/download/202468-256-intensidad-trafico-zip.zip","bytes":850636},
    {"save_as":"ubicacion_shp/2025_05.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-249-intensidad-trafico-zip/download/202468-249-intensidad-trafico-zip.zip","bytes":872376},
    {"save_as":"ubicacion_shp/2025_06.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-118-intensidad-trafico-zip/download/202468-118-intensidad-trafico-zip.zip","bytes":869032},
    {"save_as":"ubicacion_shp/2025_07.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-273-intensidad-trafico-zip/download/202468-273-intensidad-trafico-zip.zip","bytes":888950},
    {"save_as":"ubicacion_shp/2025_08.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-94-intensidad-trafico-zip/download/202468-94-intensidad-trafico-zip.zip","bytes":915765},
    {"save_as":"ubicacion_shp/2025_09.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-81-intensidad-trafico-zip/download/202468-81-intensidad-trafico-zip.zip","bytes":910755},
    {"save_as":"ubicacion_shp/2025_10.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-59-intensidad-trafico-zip/download/202468-59-intensidad-trafico-zip.zip","bytes":874011},
    {"save_as":"ubicacion_shp/2025_11.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-39-intensidad-trafico-zip/download/202468-39-intensidad-trafico-zip.zip","bytes":924616},
    {"save_as":"ubicacion_shp/2025_12.zip","url":"https://datos.madrid.es/dataset/202468-0-intensidad-trafico/resource/202468-19-intensidad-trafico-zip/download/202468-19-intensidad-trafico-zip.zip","bytes":916803}
  ];
  const ONLY = window.MADRID_ONLY || null;  // chỉ tải lại các file còn thiếu
  const todo = FILES.filter(f => !ONLY || ONLY.includes(f.save_as));
  const log = [];
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const click = (href, name) => {
    const a = document.createElement('a');
    a.href = href; a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
  };
  console.log(`Bắt đầu tải ${todo.length} file...`);
  for (const [i, f] of todo.entries()) {
    const name = 'madrid__' + f.save_as.replaceAll('/', '__');
    const entry = { save_as: f.save_as, browser_file: name, source_url: f.url, catalog_bytes: f.bytes };
    for (let attempt = 1; attempt <= 3; attempt++) {
      try {
        const res = await fetch(f.url, { credentials: 'include' });
        const type = res.headers.get('content-type') || '';
        if (!res.ok) throw new Error('HTTP ' + res.status);
        if (type.includes('text/html')) throw new Error('nhận trang HTML (có thể bị chặn)');
        const blob = await res.blob();
        Object.assign(entry, { status: 'ok', bytes: blob.size, content_type: type,
          etag: res.headers.get('etag'), last_modified: res.headers.get('last-modified'),
          final_url: res.url, retrieved_at_utc: new Date().toISOString(), error: undefined });
        if (f.bytes && blob.size !== f.bytes) entry.warning = 'dung lượng khác catalog';
        const href = URL.createObjectURL(blob);
        click(href, name);
        setTimeout(() => URL.revokeObjectURL(href), 60000);
        break;
      } catch (e) {
        if (e instanceof TypeError && attempt === 3) {
          // fetch bị chặn: tải bằng link thường
          click(f.url, name);
          Object.assign(entry, { status: 'native_download', browser_file: f.url.split('/').pop(),
            note: 'không đo được dung lượng trong trình duyệt', retrieved_at_utc: new Date().toISOString() });
          await sleep(8000);
          break;
        }
        Object.assign(entry, { status: 'error', error: String(e.message || e), attempt });
        await sleep(3000 * attempt);
      }
    }
    log.push(entry);
    console.log(`[${i + 1}/${todo.length}] ${f.save_as}: ${entry.status}${entry.warning ? ' (' + entry.warning + ')' : ''}${entry.error ? ' - ' + entry.error : ''}`);
    await sleep(1500);
  }
  const href = URL.createObjectURL(new Blob([JSON.stringify(log, null, 2)], { type: 'application/json' }));
  click(href, 'madrid_download_log.json');
  const bad = log.filter(x => x.status === 'error');
  console.log(`Xong: ${log.length - bad.length} OK, ${bad.length} lỗi.`, bad.map(x => x.save_as));
})();

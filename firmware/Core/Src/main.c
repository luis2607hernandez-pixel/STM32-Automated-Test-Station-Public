/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Main program body
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */
/* Includes ------------------------------------------------------------------*/
#include "main.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */
#include <stdio.h>
#include <string.h>
#include <math.h>
#include <stdlib.h>
#include <stdlib.h>
#include <ctype.h>
#include <errno.h>
/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN PTD */

/* USER CODE END PTD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */
#define DC_SAMPLE_RATE 10000.0f
#define DC_MIN_VOLTAGE 0.0f
#define DC_MAX_VOLTAGE 3.0f
#define DC_SETTLING_MS 100
#define VREF 3.3f
#define ADC_MAX 4095.0f
#define DAC_MAX 4095.0f

#define SHUNT_R 1.0f
#define CURRENT_GAIN 100.0f

#define PI 3.14159265358979323846f

#define SINE_SAMPLES 100
#define ADC_CHANNELS 3
#define CAPTURE_PERIODS 10

#define CAPTURE_SAMPLES \
    (SINE_SAMPLES * CAPTURE_PERIODS)

#define ADC_BUFFER_SIZE \
    (CAPTURE_SAMPLES * ADC_CHANNELS)

#define TIMER_CLOCK 170000000UL

#define MIN_FREQUENCY 10.0f
#define MAX_FREQUENCY 1000.0f

#define RX_BUFFER_SIZE 128
/* USER CODE END PD */

/* Private macro -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/

COM_InitTypeDef BspCOMInit;
ADC_HandleTypeDef hadc1;
DMA_HandleTypeDef hdma_adc1;

DAC_HandleTypeDef hdac1;
DMA_HandleTypeDef hdma_dac1_ch1;

TIM_HandleTypeDef htim6;

/* USER CODE BEGIN PV */
typedef enum
{
    MODE_AC = 0,
    MODE_DC = 1

} InstrumentMode;


InstrumentMode instrument_mode = MODE_AC;

float dc_voltage = 1.0f;

uint8_t output_enabled = 1;

float sine_frequency = 1000.0f;
float sine_amplitude = 1.0f;
float sine_offset = 1.65f;

float sample_rate = 100000.0f;

float current_offset = 1.601f;

uint32_t sine_table[SINE_SAMPLES];

uint16_t adc_buffer[ADC_BUFFER_SIZE];

volatile uint8_t adc_capture_complete = 0;
volatile uint8_t adc_capture_error = 0;

float vin = 0.0f;
float vout = 0.0f;
float vsense = 0.0f;
float current = 0.0f;

char tx_buffer[160];

char rx_buffer[RX_BUFFER_SIZE];
uint16_t rx_index = 0;

uint8_t rx_byte;
/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_DMA_Init(void);
static void MX_ADC1_Init(void);
static void MX_DAC1_Init(void);
static void MX_TIM6_Init(void);
/* USER CODE BEGIN PFP */

/* USER CODE END PFP */

/* Private user code ---------------------------------------------------------*/
/* USER CODE BEGIN 0 */

void SendResponse(const char *message)
{
    HAL_UART_Transmit(
        &hcom_uart[COM1],
        (uint8_t *)message,
        strlen(message),
        100
    );
}


void ConfigureSampleRate(float target_rate)
{
    uint32_t prescaler = 0;

    uint32_t period = (uint32_t)(
        TIMER_CLOCK / target_rate + 0.5f
    );

    while (period > 65536UL)
    {
        prescaler++;

        period = (uint32_t)(
            TIMER_CLOCK /
            ((prescaler + 1.0f) * target_rate)
            + 0.5f
        );
    }

    HAL_TIM_Base_Stop(&htim6);

    __HAL_TIM_SET_PRESCALER(
        &htim6, prescaler
    );

    __HAL_TIM_SET_AUTORELOAD(
        &htim6, period - 1
    );

    TIM6->EGR = TIM_EGR_UG;

    __HAL_TIM_CLEAR_FLAG(
        &htim6, TIM_FLAG_UPDATE
    );

    __HAL_TIM_SET_COUNTER(&htim6, 0);

    sample_rate = (float)TIMER_CLOCK /
        ((prescaler + 1.0f) * period);
}


void ConfigureTimerFrequency(float frequency)
{
    ConfigureSampleRate(
        frequency * SINE_SAMPLES
    );

    sine_frequency =
        sample_rate / SINE_SAMPLES;
}

uint32_t VoltageToDAC(float voltage)
{
    if (voltage < 0.0f)
        voltage = 0.0f;

    if (voltage > VREF)
        voltage = VREF;

    return (uint32_t)(
        (voltage / VREF) * DAC_MAX + 0.5f
    );
}

void GenerateSineTable(void)
{
    for (int i = 0; i < SINE_SAMPLES; i++)
    {
        float angle =
            2.0f * PI * i / SINE_SAMPLES;

        float voltage =
            sine_offset +
            sine_amplitude * sinf(angle);

        sine_table[i] = VoltageToDAC(voltage);
    }
}

void GenerateDCTable(float voltage)
{
    uint32_t dac_value = VoltageToDAC(voltage);

    for (int i = 0; i < SINE_SAMPLES; i++)
    {
        sine_table[i] = dac_value;
    }
}


void StartStimulus(void)
{
    // Stop the existing waveform
    HAL_TIM_Base_Stop(&htim6);

    HAL_DAC_Stop_DMA(
        &hdac1,
        DAC_CHANNEL_1
    );

    float initial_voltage;

    // Select sampling rate
    if (instrument_mode == MODE_AC)
    {
        ConfigureTimerFrequency(
            sine_frequency
        );
    }
    else
    {
        ConfigureSampleRate(
            DC_SAMPLE_RATE
        );
    }

    // Select DAC waveform
    if (!output_enabled)
    {
        GenerateDCTable(0.0f);

        initial_voltage = 0.0f;
    }
    else if (instrument_mode == MODE_AC)
    {
        GenerateSineTable();

        initial_voltage = sine_offset;
    }
    else
    {
        GenerateDCTable(dc_voltage);

        initial_voltage = dc_voltage;
    }

    // Clear previous DAC underrun
    __HAL_DAC_CLEAR_FLAG(
        &hdac1,
        DAC_FLAG_DMAUDR1
    );

    // Set initial DAC value
    if (HAL_DAC_SetValue(
            &hdac1,
            DAC_CHANNEL_1,
            DAC_ALIGN_12B_R,
            VoltageToDAC(initial_voltage)
        ) != HAL_OK)
    {
        Error_Handler();
    }

    // Start DAC DMA
    if (HAL_DAC_Start_DMA(
            &hdac1,
            DAC_CHANNEL_1,
            sine_table,
            SINE_SAMPLES,
            DAC_ALIGN_12B_R
        ) != HAL_OK)
    {
        Error_Handler();
    }

    // Start timer
    if (HAL_TIM_Base_Start(
            &htim6
        ) != HAL_OK)
    {
        Error_Handler();
    }
}


void StartSineWave(void)
{
    StartStimulus();
}


uint8_t ValidateStimulus(
    float amplitude,
    float offset
)
{
    if (!isfinite(amplitude) ||
        !isfinite(offset))
        return 0;

    if (amplitude < 0.01f)
        return 0;

    if ((offset - amplitude) < 0.1f)
        return 0;

    if ((offset + amplitude) > 3.2f)
        return 0;

    return 1;
}

void HAL_ADC_ConvCpltCallback(
    ADC_HandleTypeDef *hadc)
{
    if (hadc->Instance == ADC1)
    {
        // Stop further hardware triggers
        __HAL_TIM_DISABLE(&htim6);

        adc_capture_complete = 1;
    }
}

void HAL_ADC_ErrorCallback(
    ADC_HandleTypeDef *hadc)
{
    if (hadc->Instance == ADC1)
    {
        __HAL_TIM_DISABLE(&htim6);

        adc_capture_error = 1;
    }
}


HAL_StatusTypeDef CaptureADC(void)
{
    HAL_StatusTypeDef status;

    StartStimulus();

    uint32_t settling_ms;

    // Allow the DUT to settle
    if (instrument_mode == MODE_AC &&
        output_enabled)
    {
        settling_ms = (uint32_t)ceilf(
            5000.0f / sine_frequency
        );

        settling_ms += 20;
    }
    else
    {
        settling_ms = DC_SETTLING_MS;
    }

    HAL_Delay(settling_ms);

    HAL_TIM_Base_Stop(&htim6);

    adc_capture_complete = 0;
    adc_capture_error = 0;

    __HAL_TIM_SET_COUNTER(&htim6, 0);

    status = HAL_ADC_Start_DMA(
        &hadc1,
        (uint32_t *)adc_buffer,
        ADC_BUFFER_SIZE
    );

    if (status != HAL_OK)
    {
        return status;
    }

    status = HAL_TIM_Base_Start(&htim6);

    if (status != HAL_OK)
    {
        HAL_ADC_Stop_DMA(&hadc1);

        return status;
    }

    uint32_t timeout_ms = (uint32_t)ceilf(
        CAPTURE_SAMPLES * 1000.0f /
        sample_rate
    ) + 200;

    uint32_t start_time = HAL_GetTick();

    while (!adc_capture_complete &&
           !adc_capture_error)
    {
        if (HAL_GetTick() - start_time >
            timeout_ms)
        {
            HAL_TIM_Base_Stop(&htim6);

            HAL_ADC_Stop_DMA(&hadc1);

            return HAL_TIMEOUT;
        }
    }

    HAL_TIM_Base_Stop(&htim6);

    status = HAL_ADC_Stop_DMA(&hadc1);

    if (adc_capture_error)
    {
        return HAL_ERROR;
    }

    return status;
}


void CalculateSample(uint32_t index)
{
    vin =
        adc_buffer[3 * index]
        * VREF / ADC_MAX;

    vout =
        adc_buffer[3 * index + 1]
        * VREF / ADC_MAX;

    vsense =
        adc_buffer[3 * index + 2]
        * VREF / ADC_MAX;

    current =
        (vsense - current_offset)
        / (CURRENT_GAIN * SHUNT_R);
}


void TransmitDCMeasurement(void)
{
    uint32_t sum_vin = 0;
    uint32_t sum_vout = 0;
    uint32_t sum_vsense = 0;

    for (uint32_t i = 0;
         i < CAPTURE_SAMPLES;
         i++)
    {
        sum_vin += adc_buffer[3 * i];

        sum_vout += adc_buffer[3 * i + 1];

        sum_vsense += adc_buffer[3 * i + 2];
    }

    float avg_vin =
        (float)sum_vin / CAPTURE_SAMPLES;

    float avg_vout =
        (float)sum_vout / CAPTURE_SAMPLES;

    float avg_vsense =
        (float)sum_vsense / CAPTURE_SAMPLES;

    // Convert ADC counts to voltage

    float dc_vin =
        avg_vin * VREF / ADC_MAX;

    float dc_vout =
        avg_vout * VREF / ADC_MAX;

    float dc_vsense =
        avg_vsense * VREF / ADC_MAX;

    // Calculate DC current

    float dc_current =
        (dc_vsense - current_offset) /
        (CURRENT_GAIN * SHUNT_R);

    // Transmit results

    snprintf(
        tx_buffer,
        sizeof(tx_buffer),
        "VIN=%.6f,VOUT=%.6f,"
        "VSENSE=%.6f,I_mA=%.6f\r\n",
        dc_vin,
        dc_vout,
        dc_vsense,
        dc_current * 1000.0f
    );

    SendResponse(tx_buffer);
}


void TransmitCapture(void)
{
    SendResponse("BEGIN_CAPTURE\r\n");

    SendResponse(
        "Time_us,VIN,VOUT,VSENSE,Current_mA\r\n"
    );

    for (uint32_t i = 0;
         i < CAPTURE_SAMPLES;
         i++)
    {
        CalculateSample(i);

        float time_us =
            i * 1000000.0f / sample_rate;

        int len = snprintf(
            tx_buffer,
            sizeof(tx_buffer),

            "%.3f,%.4f,%.4f,%.4f,%.4f\r\n",

            time_us,
            vin,
            vout,
            vsense,
            current * 1000.0f
        );

        if (len > 0 &&
            len < sizeof(tx_buffer))
        {
            SendResponse(tx_buffer);
        }
    }

    SendResponse("END_CAPTURE\r\n");
}


void ProcessCommand(char *command)
{
    float value;
    char extra;

    // =================================
    // INSTRUMENT IDENTIFICATION
    // =================================

    if (strcmp(command, "*IDN?") == 0)
    {
        SendResponse(
            "STM32,Automated Test Station,V2.0\r\n"
        );
    }

    else if (strcmp(command, "PING") == 0)
    {
        SendResponse("PONG\r\n");
    }

    // =================================
    // OPERATING MODE
    // =================================

    else if (strcmp(command, "MODE AC") == 0)
    {
        instrument_mode = MODE_AC;

        StartStimulus();

        SendResponse("OK\r\n");
    }

    else if (strcmp(command, "MODE DC") == 0)
    {
        instrument_mode = MODE_DC;

        StartStimulus();

        SendResponse("OK\r\n");
    }

    else if (strcmp(command, "MODE?") == 0)
    {
        if (instrument_mode == MODE_AC)
        {
            SendResponse("AC\r\n");
        }
        else
        {
            SendResponse("DC\r\n");
        }
    }

    // =================================
    // OUTPUT CONTROL
    // =================================

    else if (strcmp(command, "OUTPUT ON") == 0)
    {
        output_enabled = 1;

        StartStimulus();

        SendResponse("OK\r\n");
    }

    else if (strcmp(command, "OUTPUT OFF") == 0)
    {
        output_enabled = 0;

        StartStimulus();

        SendResponse("OK\r\n");
    }

    else if (strcmp(command, "OUTPUT?") == 0)
    {
        if (output_enabled)
        {
            SendResponse("ON\r\n");
        }
        else
        {
            SendResponse("OFF\r\n");
        }
    }

    // =================================
    // DC VOLTAGE CONFIGURATION
    // =================================

    else if (sscanf(
        command, "VOLT %f %c",
        &value, &extra
    ) == 1)
    {
        if (isfinite(value) &&
            value >= DC_MIN_VOLTAGE &&
            value <= DC_MAX_VOLTAGE)
        {
            dc_voltage = value;

            if (instrument_mode == MODE_DC)
            {
                StartStimulus();
            }

            SendResponse("OK\r\n");
        }
        else
        {
            SendResponse(
                "ERROR: Invalid DC voltage\r\n"
            );
        }
    }

    // =================================
    // AC FREQUENCY CONFIGURATION
    // =================================

    else if (sscanf(
        command, "FREQ %f %c",
        &value, &extra
    ) == 1)
    {
        if (isfinite(value) &&
            value >= MIN_FREQUENCY &&
            value <= MAX_FREQUENCY)
        {
            sine_frequency = value;

            if (instrument_mode == MODE_AC)
            {
                StartStimulus();
            }

            SendResponse("OK\r\n");
        }
        else
        {
            SendResponse(
                "ERROR: Invalid frequency\r\n"
            );
        }
    }

    // =================================
    // AC AMPLITUDE CONFIGURATION
    // =================================

    else if (sscanf(
        command, "AMPL %f %c",
        &value, &extra
    ) == 1)
    {
        if (ValidateStimulus(
                value, sine_offset))
        {
            sine_amplitude = value;

            if (instrument_mode == MODE_AC)
            {
                StartStimulus();
            }

            SendResponse("OK\r\n");
        }
        else
        {
            SendResponse(
                "ERROR: Invalid amplitude\r\n"
            );
        }
    }

    // =================================
    // AC OFFSET CONFIGURATION
    // =================================

    else if (sscanf(
        command, "OFFSET %f %c",
        &value, &extra
    ) == 1)
    {
        if (ValidateStimulus(
                sine_amplitude, value))
        {
            sine_offset = value;

            if (instrument_mode == MODE_AC)
            {
                StartStimulus();
            }

            SendResponse("OK\r\n");
        }
        else
        {
            SendResponse(
                "ERROR: Invalid offset\r\n"
            );
        }
    }

    // =================================
    // INSTRUMENT STATUS
    // =================================

    else if (strcmp(command, "STATUS?") == 0)
    {
        snprintf(
            tx_buffer,
            sizeof(tx_buffer),
            "MODE=%s, OUTPUT=%s, "
            "FREQ=%.3f Hz, AMPL=%.3f V, "
            "OFFSET=%.3f V, DC=%.3f V, "
            "FS=%.3f Hz\r\n",

            instrument_mode == MODE_AC
                ? "AC" : "DC",

            output_enabled
                ? "ON" : "OFF",

            sine_frequency,
            sine_amplitude,
            sine_offset,
            dc_voltage,
            sample_rate
        );

        SendResponse(tx_buffer);
    }

    // =================================
    // AC WAVEFORM ACQUISITION
    // =================================

    else if (strcmp(command, "CAPTURE") == 0)
    {
        if (instrument_mode != MODE_AC)
        {
            SendResponse(
                "ERROR: AC mode required\r\n"
            );
        }
        else if (!output_enabled)
        {
            SendResponse(
                "ERROR: Output disabled\r\n"
            );
        }
        else if (CaptureADC() == HAL_OK)
        {
            TransmitCapture();
        }
        else
        {
            SendResponse(
                "ERROR: Capture failed\r\n"
            );
        }
    }

    // =================================
    // DC MEASUREMENT
    // =================================

    else if (strcmp(command, "MEAS:DC?") == 0)
    {
        if (instrument_mode != MODE_DC)
        {
            SendResponse(
                "ERROR: DC mode required\r\n"
            );
        }
        else if (CaptureADC() == HAL_OK)
        {
            TransmitDCMeasurement();
        }
        else
        {
            SendResponse(
                "ERROR: DC measurement failed\r\n"
            );
        }
    }

    // =================================
    // HELP
    // =================================

    else if (strcmp(command, "HELP") == 0)
    {
        SendResponse(
            "*IDN?\r\n"
            "PING\r\n"
            "MODE AC\r\n"
            "MODE DC\r\n"
            "MODE?\r\n"
            "OUTPUT ON\r\n"
            "OUTPUT OFF\r\n"
            "OUTPUT?\r\n"
            "VOLT <V>\r\n"
            "FREQ <Hz>\r\n"
            "AMPL <Vpeak>\r\n"
            "OFFSET <V>\r\n"
            "STATUS?\r\n"
            "CAPTURE\r\n"
            "MEAS:DC?\r\n"
            "HELP\r\n"
        );
    }

    else
    {
        SendResponse(
            "ERROR: Unknown command\r\n"
        );
    }
}


void ReceiveCommand(void)
{
    static uint8_t overflow = 0;

    if (HAL_UART_Receive(
        &hcom_uart[COM1],
        &rx_byte,
        1,
        10
    ) == HAL_OK)
    {
        if (rx_byte == '\n' ||
            rx_byte == '\r')
        {
            if (overflow)
            {
                SendResponse(
                    "ERROR: Command too long\r\n"
                );

                overflow = 0;
                rx_index = 0;
            }
            else if (rx_index > 0)
            {
                rx_buffer[rx_index] = '\0';

                ProcessCommand(rx_buffer);

                rx_index = 0;
            }
        }
        else if (!overflow)
        {
            if (rx_index < RX_BUFFER_SIZE - 1)
            {
                rx_buffer[rx_index++] = rx_byte;
            }
            else
            {
                overflow = 1;
            }
        }
    }
}

/* USER CODE END 0 */

/**
  * @brief  The application entry point.
  * @retval int
  */
int main(void)
{

  /* USER CODE BEGIN 1 */

  /* USER CODE END 1 */

  /* MCU Configuration--------------------------------------------------------*/

  /* Reset of all peripherals, Initializes the Flash interface and the Systick. */
  HAL_Init();

  /* USER CODE BEGIN Init */

  /* USER CODE END Init */

  /* Configure the system clock */
  SystemClock_Config();

  /* USER CODE BEGIN SysInit */

  /* USER CODE END SysInit */

  /* Initialize all configured peripherals */
  MX_GPIO_Init();
  MX_DMA_Init();
  MX_ADC1_Init();
  MX_DAC1_Init();
  MX_TIM6_Init();
  /* USER CODE BEGIN 2 */
  if (HAL_ADCEx_Calibration_Start(
          &hadc1,
          ADC_SINGLE_ENDED
      ) != HAL_OK)
  {
      Error_Handler();
  }

  StartStimulus();

  HAL_Delay(100);
  /* USER CODE END 2 */

  /* Initialize led */
  BSP_LED_Init(LED_GREEN);

  /* Initialize USER push-button, will be used to trigger an interrupt each time it's pressed.*/
  BSP_PB_Init(BUTTON_USER, BUTTON_MODE_EXTI);

  /* Initialize COM1 port (115200, 8 bits (7-bit data + 1 stop bit), no parity */
  BspCOMInit.BaudRate   = 115200;
  BspCOMInit.WordLength = COM_WORDLENGTH_8B;
  BspCOMInit.StopBits   = COM_STOPBITS_1;
  BspCOMInit.Parity     = COM_PARITY_NONE;
  BspCOMInit.HwFlowCtl  = COM_HWCONTROL_NONE;
  if (BSP_COM_Init(COM1, &BspCOMInit) != BSP_ERROR_NONE)
  {
    Error_Handler();
  }

  /* Infinite loop */
  /* USER CODE BEGIN WHILE */
  while (1)
  {

    /* USER CODE END WHILE */

    /* USER CODE BEGIN 3 */

	  ReceiveCommand();

  }
  /* USER CODE END 3 */
}

/**
  * @brief System Clock Configuration
  * @retval None
  */
void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

  /** Configure the main internal regulator output voltage
  */
  HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1_BOOST);

  /** Initializes the RCC Oscillators according to the specified parameters
  * in the RCC_OscInitTypeDef structure.
  */
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI;
  RCC_OscInitStruct.HSIState = RCC_HSI_ON;
  RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSI;
  RCC_OscInitStruct.PLL.PLLM = RCC_PLLM_DIV4;
  RCC_OscInitStruct.PLL.PLLN = 85;
  RCC_OscInitStruct.PLL.PLLP = RCC_PLLP_DIV2;
  RCC_OscInitStruct.PLL.PLLQ = RCC_PLLQ_DIV2;
  RCC_OscInitStruct.PLL.PLLR = RCC_PLLR_DIV2;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
  {
    Error_Handler();
  }

  /** Initializes the CPU, AHB and APB buses clocks
  */
  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK
                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV1;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;

  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_4) != HAL_OK)
  {
    Error_Handler();
  }
}

/**
  * @brief ADC1 Initialization Function
  * @param None
  * @retval None
  */
static void MX_ADC1_Init(void)
{

  /* USER CODE BEGIN ADC1_Init 0 */

  /* USER CODE END ADC1_Init 0 */

  ADC_MultiModeTypeDef multimode = {0};
  ADC_ChannelConfTypeDef sConfig = {0};

  /* USER CODE BEGIN ADC1_Init 1 */

  /* USER CODE END ADC1_Init 1 */

  /** Common config
  */
  hadc1.Instance = ADC1;
  hadc1.Init.ClockPrescaler = ADC_CLOCK_SYNC_PCLK_DIV4;
  hadc1.Init.Resolution = ADC_RESOLUTION_12B;
  hadc1.Init.DataAlign = ADC_DATAALIGN_RIGHT;
  hadc1.Init.GainCompensation = 0;
  hadc1.Init.ScanConvMode = ADC_SCAN_ENABLE;
  hadc1.Init.EOCSelection = ADC_EOC_SINGLE_CONV;
  hadc1.Init.LowPowerAutoWait = DISABLE;
  hadc1.Init.ContinuousConvMode = DISABLE;
  hadc1.Init.NbrOfConversion = 3;
  hadc1.Init.DiscontinuousConvMode = DISABLE;
  hadc1.Init.ExternalTrigConv = ADC_EXTERNALTRIG_T6_TRGO;
  hadc1.Init.ExternalTrigConvEdge = ADC_EXTERNALTRIGCONVEDGE_RISING;
  hadc1.Init.DMAContinuousRequests = ENABLE;
  hadc1.Init.Overrun = ADC_OVR_DATA_PRESERVED;
  hadc1.Init.OversamplingMode = DISABLE;
  if (HAL_ADC_Init(&hadc1) != HAL_OK)
  {
    Error_Handler();
  }

  /** Configure the ADC multi-mode
  */
  multimode.Mode = ADC_MODE_INDEPENDENT;
  if (HAL_ADCEx_MultiModeConfigChannel(&hadc1, &multimode) != HAL_OK)
  {
    Error_Handler();
  }

  /** Configure Regular Channel
  */
  sConfig.Channel = ADC_CHANNEL_1;
  sConfig.Rank = ADC_REGULAR_RANK_1;
  sConfig.SamplingTime = ADC_SAMPLETIME_47CYCLES_5;
  sConfig.SingleDiff = ADC_SINGLE_ENDED;
  sConfig.OffsetNumber = ADC_OFFSET_NONE;
  sConfig.Offset = 0;
  if (HAL_ADC_ConfigChannel(&hadc1, &sConfig) != HAL_OK)
  {
    Error_Handler();
  }

  /** Configure Regular Channel
  */
  sConfig.Channel = ADC_CHANNEL_2;
  sConfig.Rank = ADC_REGULAR_RANK_2;
  if (HAL_ADC_ConfigChannel(&hadc1, &sConfig) != HAL_OK)
  {
    Error_Handler();
  }

  /** Configure Regular Channel
  */
  sConfig.Channel = ADC_CHANNEL_6;
  sConfig.Rank = ADC_REGULAR_RANK_3;
  if (HAL_ADC_ConfigChannel(&hadc1, &sConfig) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN ADC1_Init 2 */

  /* USER CODE END ADC1_Init 2 */

}

/**
  * @brief DAC1 Initialization Function
  * @param None
  * @retval None
  */
static void MX_DAC1_Init(void)
{

  /* USER CODE BEGIN DAC1_Init 0 */

  /* USER CODE END DAC1_Init 0 */

  DAC_ChannelConfTypeDef sConfig = {0};

  /* USER CODE BEGIN DAC1_Init 1 */

  /* USER CODE END DAC1_Init 1 */

  /** DAC Initialization
  */
  hdac1.Instance = DAC1;
  if (HAL_DAC_Init(&hdac1) != HAL_OK)
  {
    Error_Handler();
  }

  /** DAC channel OUT1 config
  */
  sConfig.DAC_HighFrequency = DAC_HIGH_FREQUENCY_INTERFACE_MODE_AUTOMATIC;
  sConfig.DAC_DMADoubleDataMode = DISABLE;
  sConfig.DAC_SignedFormat = DISABLE;
  sConfig.DAC_SampleAndHold = DAC_SAMPLEANDHOLD_DISABLE;
  sConfig.DAC_Trigger = DAC_TRIGGER_T6_TRGO;
  sConfig.DAC_Trigger2 = DAC_TRIGGER_NONE;
  sConfig.DAC_OutputBuffer = DAC_OUTPUTBUFFER_ENABLE;
  sConfig.DAC_ConnectOnChipPeripheral = DAC_CHIPCONNECT_EXTERNAL;
  sConfig.DAC_UserTrimming = DAC_TRIMMING_FACTORY;
  if (HAL_DAC_ConfigChannel(&hdac1, &sConfig, DAC_CHANNEL_1) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN DAC1_Init 2 */

  /* USER CODE END DAC1_Init 2 */

}

/**
  * @brief TIM6 Initialization Function
  * @param None
  * @retval None
  */
static void MX_TIM6_Init(void)
{

  /* USER CODE BEGIN TIM6_Init 0 */

  /* USER CODE END TIM6_Init 0 */

  TIM_MasterConfigTypeDef sMasterConfig = {0};

  /* USER CODE BEGIN TIM6_Init 1 */

  /* USER CODE END TIM6_Init 1 */
  htim6.Instance = TIM6;
  htim6.Init.Prescaler = 0;
  htim6.Init.CounterMode = TIM_COUNTERMODE_UP;
  htim6.Init.Period = 1699;
  htim6.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;
  if (HAL_TIM_Base_Init(&htim6) != HAL_OK)
  {
    Error_Handler();
  }
  sMasterConfig.MasterOutputTrigger = TIM_TRGO_UPDATE;
  sMasterConfig.MasterSlaveMode = TIM_MASTERSLAVEMODE_DISABLE;
  if (HAL_TIMEx_MasterConfigSynchronization(&htim6, &sMasterConfig) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN TIM6_Init 2 */

  /* USER CODE END TIM6_Init 2 */

}

/**
  * Enable DMA controller clock
  */
static void MX_DMA_Init(void)
{

  /* DMA controller clock enable */
  __HAL_RCC_DMAMUX1_CLK_ENABLE();
  __HAL_RCC_DMA1_CLK_ENABLE();

  /* DMA interrupt init */
  /* DMA1_Channel1_IRQn interrupt configuration */
  HAL_NVIC_SetPriority(DMA1_Channel1_IRQn, 0, 0);
  HAL_NVIC_EnableIRQ(DMA1_Channel1_IRQn);
  /* DMA1_Channel2_IRQn interrupt configuration */
  HAL_NVIC_SetPriority(DMA1_Channel2_IRQn, 0, 0);
  HAL_NVIC_EnableIRQ(DMA1_Channel2_IRQn);

}

/**
  * @brief GPIO Initialization Function
  * @param None
  * @retval None
  */
static void MX_GPIO_Init(void)
{
  /* USER CODE BEGIN MX_GPIO_Init_1 */

  /* USER CODE END MX_GPIO_Init_1 */

  /* GPIO Ports Clock Enable */
  __HAL_RCC_GPIOC_CLK_ENABLE();
  __HAL_RCC_GPIOF_CLK_ENABLE();
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();

  /* USER CODE BEGIN MX_GPIO_Init_2 */

  /* USER CODE END MX_GPIO_Init_2 */
}

/* USER CODE BEGIN 4 */

/* USER CODE END 4 */

/**
  * @brief  This function is executed in case of error occurrence.
  * @retval None
  */
void Error_Handler(void)
{
  /* USER CODE BEGIN Error_Handler_Debug */
  /* User can add his own implementation to report the HAL error return state */
  __disable_irq();
  while (1)
  {
  }
  /* USER CODE END Error_Handler_Debug */
}
#ifdef USE_FULL_ASSERT
/**
  * @brief  Reports the name of the source file and the source line number
  *         where the assert_param error has occurred.
  * @param  file: pointer to the source file name
  * @param  line: assert_param error line source number
  * @retval None
  */
void assert_failed(uint8_t *file, uint32_t line)
{
  /* USER CODE BEGIN 6 */
  /* User can add his own implementation to report the file name and line number,
     ex: printf("Wrong parameters value: file %s on line %d\r\n", file, line) */
  /* USER CODE END 6 */
}
#endif /* USE_FULL_ASSERT */
